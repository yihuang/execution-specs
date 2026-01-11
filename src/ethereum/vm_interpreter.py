"""
Refactored EVM Interpreter using VM Interface.

This module provides a refactored interpreter that uses the VM interface
to execute code, allowing different VM implementations to be plugged in.
"""

from typing import Any, Optional, Set, Tuple
from dataclasses import dataclass

from ethereum_types.bytes import Bytes, Bytes0, Bytes32
from ethereum_types.numeric import U256, U64, Uint

from .exceptions import EthereumException

from .vm_interface import VMManager, VMMessage, VMEnvironment, Address, Log
from .vm_adapters import EVMAdapter

# Import state operations
from .forks.shanghai.state import (
    begin_transaction,
    commit_transaction,
    rollback_transaction,
    destroy_storage,
    mark_account_created,
    increment_nonce,
    move_ether,
    set_code,
)


class VMInterpreter:
    """
    Refactored interpreter that uses the VM interface for execution.

    This interpreter can work with any VM implementation that implements
    the VMInterface, not just the stack-based EVM.
    """

    def __init__(self):
        self.vm_manager = VMManager()
        # Register the EVM adapter by default
        self.vm_manager.register_vm("evm", EVMAdapter)
        # Default to EVM for now
        self.default_vm = "evm"

    def process_message_call(self, message: VMMessage) -> "MessageCallOutput":
        """
        Process a message call using the appropriate VM.

        Parameters
        ----------
        message : VMMessage
            The message to execute.

        Returns
        -------
        MessageCallOutput
            The result of the execution.
        """
        # Select VM based on code
        vm = self.vm_manager.select_vm_for_code(message.code)

        # Execute the code
        vm_state = vm.execute(message)

        # Create output
        return MessageCallOutput(
            gas_left=vm_state.gas_left,
            refund_counter=U256(vm_state.refund_counter),
            logs=vm_state.logs,
            accounts_to_delete=vm_state.accounts_to_delete,
            error=vm_state.error,
        )

    def process_create_message(self, message: VMMessage) -> "VMState":
        """
        Process a contract creation message.

        Parameters
        ----------
        message : VMMessage
            The creation message.

        Returns
        -------
        VMState
            The resulting VM state.
        """
        state = message.environment.state

        # Take snapshot of state before processing
        begin_transaction(state)

        # Handle storage destruction for collisions
        destroy_storage(state, message.current_target)
        mark_account_created(state, message.current_target)
        increment_nonce(state, message.current_target)

        # Execute the code
        vm = self.vm_manager.select_vm_for_code(message.code)
        vm_state = vm.execute(message)

        if not vm_state.error:
            contract_code = vm_state.output
            # Validate and set contract code
            from .forks.shanghai.vm.gas import GAS_CODE_DEPOSIT
            from .forks.shanghai.vm.interpreter import MAX_CODE_SIZE
            from .forks.shanghai.vm.exceptions import (
                InvalidContractPrefix,
                OutOfGasError,
            )

            contract_code_gas = Uint(len(contract_code)) * GAS_CODE_DEPOSIT

            try:
                if len(contract_code) > 0:
                    if contract_code[0] == 0xEF:
                        raise InvalidContractPrefix

                # Charge gas for code deposit
                self._charge_gas(vm_state, contract_code_gas)

                if len(contract_code) > MAX_CODE_SIZE:
                    raise OutOfGasError

            except EthereumException as error:
                rollback_transaction(state)
                vm_state.gas_left = Uint(0)
                vm_state.output = b""
                vm_state.error = error
            else:
                set_code(state, message.current_target, contract_code)
                commit_transaction(state)
        else:
            rollback_transaction(state)

        return vm_state

    def process_message(self, message: VMMessage) -> "VMState":
        """
        Process a regular message call.

        Parameters
        ----------
        message : VMMessage
            The message to execute.

        Returns
        -------
        VMState
            The resulting VM state.
        """
        state = message.environment.state
        from .forks.shanghai.vm.interpreter import STACK_DEPTH_LIMIT

        if message.depth > STACK_DEPTH_LIMIT:
            from .forks.shanghai.vm.exceptions import StackDepthLimitError
            raise StackDepthLimitError("Stack depth limit reached")

        # Take snapshot of state before processing
        begin_transaction(state)

        # Transfer value if needed
        if hasattr(message, 'should_transfer_value') and message.should_transfer_value:
            if hasattr(message, 'value') and message.value != 0:
                move_ether(
                    state, message.caller, message.current_target, message.value
                )

        # Execute the code
        vm = self.vm_manager.select_vm_for_code(message.code)
        vm_state = vm.execute(message)

        if vm_state.error:
            rollback_transaction(state)
        else:
            commit_transaction(state)

        return vm_state

    def _charge_gas(self, vm_state: "VMState", amount: Uint) -> None:
        """
        Charge gas from VM state.

        Parameters
        ----------
        vm_state : VMState
            The VM state to charge gas from.
        amount : Uint
            Amount of gas to charge.
        """
        # Simplified gas charging - would need proper integration
        if vm_state.gas_left < amount:
            from .forks.shanghai.vm.exceptions import OutOfGasError
            raise OutOfGasError
        vm_state.gas_left -= amount


@dataclass
class MessageCallOutput:
    """
    Output of a particular message call.

    Contains the following:
          1. `gas_left`: remaining gas after execution.
          2. `refund_counter`: gas to refund after execution.
          3. `logs`: list of `Log` generated during execution.
          4. `accounts_to_delete`: Contracts which have self-destructed.
          5. `error`: The error from the execution if any.
    """

    gas_left: Uint
    refund_counter: U256
    logs: Tuple[Log, ...]
    accounts_to_delete: Set[Address]
    error: Optional[EthereumException]


# Example usage function
def execute_with_vm_interface(
    code: Bytes,
    caller: Address,
    value: U256,
    gas: Uint,
    state: Any,
    chain_id: U64 = U64(1),
    block_gas_limit: Uint = Uint(30000000),
    coinbase: Address = bytes(20),
    block_number: Uint = Uint(0),
    base_fee_per_gas: Uint = Uint(0),
    block_time: U256 = U256(0),
    prev_randao: Bytes32 = bytes(32),
) -> MessageCallOutput:
    """
    Execute code using the VM interface.

    This is a convenience function that sets up the environment and
    executes code using the appropriate VM.

    Parameters
    ----------
    code : Bytes
        The code to execute.
    caller : Address
        The caller address.
    value : U256
        The value to transfer.
    gas : Uint
        The gas provided.
    state : Any
        The state to execute in.
    **environment_args
        Additional environment parameters.

    Returns
    -------
    MessageCallOutput
        The execution result.
    """
    # Create environment
    environment = VMEnvironment(
        state=state,
        chain_id=chain_id,
        block_gas_limit=block_gas_limit,
        block_hashes=[],  # Would need actual block hashes
        coinbase=coinbase,
        block_number=block_number,
        base_fee_per_gas=base_fee_per_gas,
        block_time=block_time,
        prev_randao=prev_randao,
    )

    # Create message
    message = VMMessage(
        caller=caller,
        target=Bytes0(b""),  # Contract creation
        current_target=Address(b"\x00" * 20),  # Would need proper address
        gas=gas,
        value=value,
        data=Bytes(b""),
        code=code,
        depth=Uint(0),
        is_static=False,
        environment=environment,
    )

    # Create interpreter and execute
    interpreter = VMInterpreter()
    return interpreter.process_message_call(message)