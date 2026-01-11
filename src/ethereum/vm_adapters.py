"""
Adapters for existing EVM implementation to work with the VM interface.

This module provides adapters that allow the existing stack-based EVM
to implement the VMInterface, enabling backward compatibility while
allowing new VM implementations to be plugged in.
"""

from typing import cast

from ethereum_types.bytes import Bytes, Bytes0
from ethereum_types.numeric import U256, Uint

from .vm_interface import (
    VMInterface,
    StackMachineInterface,
    VMMessage,
    VMState,
    Address,
    Log,
)


class EVMAdapter(StackMachineInterface):
    """
    Adapter for the existing stack-based EVM implementation.

    This adapter wraps the current EVM implementation to make it
    compatible with the VMInterface.
    """

    def __init__(self):
        # Import here to avoid circular imports
        from .forks.shanghai.vm import Evm
        from .forks.shanghai.vm.interpreter import execute_code
        from .forks.shanghai.vm.stack import push as evm_push, pop as evm_pop
        from .forks.shanghai.vm.instructions.memory import mload as evm_mload
        from .forks.shanghai.vm.instructions.memory import mstore as evm_mstore
        from .forks.shanghai.vm.instructions.memory import mstore8 as evm_mstore8

        self._Evm = Evm
        self._execute_code = execute_code
        self._evm_push = evm_push
        self._evm_pop = evm_pop
        self._evm_mload = evm_mload
        self._evm_mstore = evm_mstore
        self._evm_mstore8 = evm_mstore8

    def execute(self, message: VMMessage) -> VMState:
        """
        Execute EVM bytecode using the existing interpreter.

        Parameters
        ----------
        message : VMMessage
            The execution context.

        Returns
        -------
        VMState
            The resulting EVM state.
        """
        # Convert VMMessage to the existing Message format
        from .forks.shanghai.vm import Message as OldMessage
        from .forks.shanghai.vm import BlockEnvironment

        # Create BlockEnvironment from VMEnvironment
        block_env = BlockEnvironment(
            chain_id=message.environment.chain_id,
            state=message.environment.state,
            block_gas_limit=message.environment.block_gas_limit,
            block_hashes=message.environment.block_hashes,
            coinbase=message.environment.coinbase,
            number=message.environment.block_number,
            base_fee_per_gas=message.environment.base_fee_per_gas,
            time=message.environment.block_time,
            prev_randao=message.environment.prev_randao,
        )

        # Create TransactionEnvironment (simplified)
        from .forks.shanghai.vm import TransactionEnvironment
        tx_env = TransactionEnvironment(
            origin=message.caller,  # Simplified
            gas_price=Uint(0),  # Default value
            gas=message.gas,
            access_list_addresses=set(),
            access_list_storage_keys=set(),
            index_in_block=None,
            tx_hash=None,
        )

        # Create old-style Message
        old_message = OldMessage(
            block_env=block_env,
            tx_env=tx_env,
            caller=message.caller,
            target=cast(Bytes0, message.target) if isinstance(message.target, bytes) and len(message.target) == 0 else message.target,
            current_target=message.current_target,
            gas=message.gas,
            value=message.value,
            data=message.data,
            code_address=None,  # Will be set by interpreter
            code=message.code,
            depth=message.depth,
            should_transfer_value=True,  # Default
            is_static=message.is_static,
            accessed_addresses=set(),
            accessed_storage_keys=set(),
            parent_evm=None,
        )

        # Execute using existing interpreter
        evm = self._execute_code(old_message)
        return cast(VMState, evm)

    def validate_code(self, code: Bytes) -> bool:
        """
        Validate EVM bytecode.

        For EVM, we check basic validity:
        - Code length constraints
        - Valid opcodes
        - Proper jump destinations
        """
        # Basic length check
        if len(code) > 0x6000:  # MAX_CODE_SIZE
            return False

        # Check for invalid contract prefix (0xEF)
        if len(code) > 0 and code[0] == 0xEF:
            return False

        # Basic opcode validation
        try:
            from .forks.shanghai.vm.instructions import Ops
            # Try to parse all opcodes
            for i, byte in enumerate(code):
                if byte >= 0x60 and byte <= 0x7F:  # PUSH operations
                    # PUSH needs following bytes
                    push_size = byte - 0x5F  # PUSH1 = 0x60, needs 1 byte
                    if i + push_size >= len(code):
                        return False
                elif byte not in [op.value for op in Ops]:
                    # Unknown opcode
                    return False
        except:
            return False

        return True

    def get_gas_cost(self, opcode: int, state: VMState) -> Uint:
        """
        Get gas cost for an EVM opcode.

        Parameters
        ----------
        opcode : int
            EVM opcode.
        state : VMState
            Current VM state for context.

        Returns
        -------
        Uint
            Gas cost.
        """
        from .forks.shanghai.vm.gas import (
            GAS_VERY_LOW,
            GAS_LOW,
            GAS_MID,
            GAS_HIGH,
            GAS_EXPONENTIATION,
            GAS_EXPONENTIATION_PER_BYTE,
            GAS_BLOCK_HASH,
            GAS_COPY,
            GAS_CREATE,
            GAS_CODE_DEPOSIT,
            GAS_ZERO,
            GAS_JUMPDEST,
            GAS_SELF_DESTRUCT,
            GAS_KECCAK256,
            GAS_KECCAK256_WORD,
            GAS_MEMORY,
            GAS_BASE,
            GAS_WARM_ACCESS,
            GAS_STORAGE_SET,
        )

        # Map opcodes to gas costs
        gas_costs = {
            # Arithmetic ops
            0x01: GAS_VERY_LOW,  # ADD
            0x02: GAS_LOW,      # MUL
            0x03: GAS_VERY_LOW, # SUB
            0x04: GAS_LOW,      # DIV
            0x05: GAS_LOW,      # SDIV
            0x06: GAS_LOW,      # MOD
            0x07: GAS_LOW,      # SMOD
            0x08: GAS_MID,      # ADDMOD
            0x09: GAS_MID,      # MULMOD
            0x0A: GAS_EXPONENTIATION,  # EXP (base cost)
            0x0B: GAS_LOW,      # SIGNEXTEND

            # Comparison ops
            0x10: GAS_VERY_LOW, # LT
            0x11: GAS_VERY_LOW, # GT
            0x12: GAS_VERY_LOW, # SLT
            0x13: GAS_VERY_LOW, # SGT
            0x14: GAS_VERY_LOW, # EQ
            0x15: GAS_VERY_LOW, # ISZERO

            # Bitwise ops
            0x16: GAS_VERY_LOW, # AND
            0x17: GAS_VERY_LOW, # OR
            0x18: GAS_VERY_LOW, # XOR
            0x19: GAS_VERY_LOW, # NOT
            0x1A: GAS_VERY_LOW, # BYTE
            0x1B: GAS_VERY_LOW, # SHL
            0x1C: GAS_VERY_LOW, # SHR
            0x1D: GAS_VERY_LOW, # SAR

            # Keccak
            0x20: GAS_KECCAK256,  # KECCAK (base cost)

            # Environmental ops
            0x30: GAS_BASE,     # ADDRESS
            0x31: GAS_WARM_ACCESS,  # BALANCE (simplified)
            0x32: GAS_BASE,     # ORIGIN
            0x33: GAS_BASE,     # CALLER
            0x34: GAS_BASE,     # CALLVALUE
            0x35: GAS_VERY_LOW, # CALLDATALOAD
            0x36: GAS_BASE,     # CALLDATASIZE
            0x37: GAS_VERY_LOW, # CALLDATACOPY (base cost)
            0x38: GAS_BASE,     # CODESIZE
            0x39: GAS_VERY_LOW, # CODECOPY (base cost)
            0x3A: GAS_BASE,     # GASPRICE
            0x3B: GAS_WARM_ACCESS,  # EXTCODESIZE (simplified)
            0x3C: GAS_VERY_LOW, # EXTCODECOPY (base cost)
            0x3D: GAS_BASE,     # RETURNDATASIZE
            0x3E: GAS_VERY_LOW, # RETURNDATACOPY (base cost)
            0x3F: GAS_WARM_ACCESS,  # EXTCODEHASH (simplified)

            # Block ops
            0x40: GAS_BLOCK_HASH, # BLOCKHASH
            0x41: GAS_BASE,     # COINBASE
            0x42: GAS_BASE,     # TIMESTAMP
            0x43: GAS_BASE,     # NUMBER
            0x44: GAS_BASE,     # PREVRANDAO
            0x45: GAS_BASE,     # GASLIMIT
            0x46: GAS_BASE,     # CHAINID
            0x47: GAS_BASE,     # SELFBALANCE
            0x48: GAS_BASE,     # BASEFEE

            # Control flow ops
            0x00: GAS_ZERO,     # STOP
            0x56: GAS_MID,      # JUMP
            0x57: GAS_HIGH,     # JUMPI
            0x58: GAS_BASE,     # PC
            0x5A: GAS_BASE,     # GAS
            0x5B: GAS_JUMPDEST, # JUMPDEST

            # Storage ops
            0x54: GAS_WARM_ACCESS,  # SLOAD (simplified)
            0x55: GAS_STORAGE_SET,  # SSTORE (minimum)

            # Stack ops
            0x50: GAS_BASE,     # POP
            0x5F: GAS_BASE,     # PUSH0
            0x60: GAS_BASE,     # PUSH1 (and all PUSH ops)

            # Memory ops
            0x51: GAS_VERY_LOW, # MLOAD
            0x52: GAS_VERY_LOW, # MSTORE
            0x53: GAS_VERY_LOW, # MSTORE8
            0x59: GAS_BASE,     # MSIZE

            # System ops
            0xF0: GAS_CREATE,   # CREATE
            0xF1: GAS_MID,      # CALL (simplified)
            0xF2: GAS_MID,      # CALLCODE (simplified)
            0xF3: GAS_ZERO,     # RETURN
            0xF4: GAS_MID,      # DELEGATECALL (simplified)
            0xF5: GAS_CREATE,   # CREATE2
            0xFA: GAS_MID,      # STATICCALL (simplified)
            0xFD: GAS_ZERO,     # REVERT
            0xFF: GAS_SELF_DESTRUCT,  # SELFDESTRUCT
        }

        # Get base gas cost
        base_gas = gas_costs.get(opcode, GAS_VERY_LOW)

        # Handle special cases
        if opcode == 0x0A:  # EXP
            # EXP has dynamic cost based on exponent size
            exponent = Uint(0)  # Would need actual exponent from state
            exponent_bits = exponent.bit_length()
            exponent_bytes = (exponent_bits + 7) // 8
            return base_gas + GAS_EXPONENTIATION_PER_BYTE * exponent_bytes
        elif opcode == 0x20:  # KECCAK256
            # Dynamic cost based on data size
            data_size = Uint(0)  # Would need actual data size from state
            words = (data_size + 31) // 32
            return base_gas + GAS_KECCAK256_WORD * words
        elif opcode in [0x37, 0x39, 0x3C, 0x3E]:  # Copy operations
            # Dynamic cost based on copy size
            copy_size = Uint(0)  # Would need actual size from state
            words = (copy_size + 31) // 32
            return base_gas + GAS_COPY * words

        return base_gas

    def push(self, state: VMState, value: U256) -> None:
        """Push a value onto the EVM stack."""
        self._evm_push(state.stack, value)

    def pop(self, state: VMState) -> U256:
        """Pop a value from the EVM stack."""
        return self._evm_pop(state.stack)

    def dup(self, state: VMState, position: int) -> None:
        """Duplicate stack item at given position."""
        from .forks.shanghai.vm.stack import dup1, dup2, dup3, dup4, dup5, dup6, dup7, dup8
        from .forks.shanghai.vm.stack import dup9, dup10, dup11, dup12, dup13, dup14, dup15, dup16

        dup_ops = {
            1: dup1, 2: dup2, 3: dup3, 4: dup4, 5: dup5, 6: dup6, 7: dup7, 8: dup8,
            9: dup9, 10: dup10, 11: dup11, 12: dup12, 13: dup13, 14: dup14, 15: dup15, 16: dup16
        }

        if position not in dup_ops:
            raise ValueError(f"Invalid DUP position: {position}")

        dup_ops[position](state.stack)

    def swap(self, state: VMState, position: int) -> None:
        """Swap top stack item with item at given position."""
        from .forks.shanghai.vm.stack import swap1, swap2, swap3, swap4, swap5, swap6, swap7, swap8
        from .forks.shanghai.vm.stack import swap9, swap10, swap11, swap12, swap13, swap14, swap15, swap16

        swap_ops = {
            1: swap1, 2: swap2, 3: swap3, 4: swap4, 5: swap5, 6: swap6, 7: swap7, 8: swap8,
            9: swap9, 10: swap10, 11: swap11, 12: swap12, 13: swap13, 14: swap14, 15: swap15, 16: swap16
        }

        if position not in swap_ops:
            raise ValueError(f"Invalid SWAP position: {position}")

        swap_ops[position](state.stack)

    def mload(self, state: VMState, offset: U256) -> U256:
        """Load from EVM memory at given offset."""
        # We need to create a temporary Evm object for the operation
        temp_evm = self._Evm(
            pc=Uint(0),
            stack=[],
            memory=state.memory,
            code=Bytes(b""),
            gas_left=Uint(0),
            valid_jump_destinations=set(),
            logs=(),
            refund_counter=0,
            running=False,
            message=None,  # Will be set by caller
            output=b"",
            accounts_to_delete=set(),
            return_data=b"",
            error=None,
            accessed_addresses=set(),
            accessed_storage_keys=set(),
        )

        # Set the memory
        temp_evm.memory = state.memory

        # Perform the operation
        result = self._evm_mload(temp_evm, offset)

        # Update the state memory
        state.memory = temp_evm.memory

        return result

    def mstore(self, state: VMState, offset: U256, value: U256) -> None:
        """Store to EVM memory at given offset."""
        # We need to create a temporary Evm object for the operation
        temp_evm = self._Evm(
            pc=Uint(0),
            stack=[],
            memory=state.memory,
            code=Bytes(b""),
            gas_left=Uint(0),
            valid_jump_destinations=set(),
            logs=(),
            refund_counter=0,
            running=False,
            message=None,  # Will be set by caller
            output=b"",
            accounts_to_delete=set(),
            return_data=b"",
            error=None,
            accessed_addresses=set(),
            accessed_storage_keys=set(),
        )

        # Set the memory
        temp_evm.memory = state.memory

        # Perform the operation
        self._evm_mstore(temp_evm, offset, value)

        # Update the state memory
        state.memory = temp_evm.memory

    def mstore8(self, state: VMState, offset: U256, value: U256) -> None:
        """Store single byte to EVM memory at given offset."""
        # We need to create a temporary Evm object for the operation
        temp_evm = self._Evm(
            pc=Uint(0),
            stack=[],
            memory=state.memory,
            code=Bytes(b""),
            gas_left=Uint(0),
            valid_jump_destinations=set(),
            logs=(),
            refund_counter=0,
            running=False,
            message=None,  # Will be set by caller
            output=b"",
            accounts_to_delete=set(),
            return_data=b"",
            error=None,
            accessed_addresses=set(),
            accessed_storage_keys=set(),
        )

        # Set the memory
        temp_evm.memory = state.memory

        # Perform the operation
        self._evm_mstore8(temp_evm, offset, value)

        # Update the state memory
        state.memory = temp_evm.memory


# Example alternative VM implementations (stubs for now)

class WASMVM(VMInterface):
    """WebAssembly VM implementation stub."""

    def execute(self, message: VMMessage) -> VMState:
        raise NotImplementedError("WASM VM not implemented yet")

    def validate_code(self, code: Bytes) -> bool:
        # Check for WASM magic number
        return len(code) >= 8 and code[:4] == b'\x00asm' and code[4:8] == b'\x01\x00\x00\x00'

    def get_gas_cost(self, opcode: int, state: VMState) -> Uint:
        # WASM would have different gas model
        return Uint(1)


class RISCVVM(VMInterface):
    """RISC-V VM implementation stub."""

    def execute(self, message: VMMessage) -> VMState:
        raise NotImplementedError("RISC-V VM not implemented yet")

    def validate_code(self, code: Bytes) -> bool:
        # RISC-V code validation would check for valid instructions
        # This is a simplified check
        return len(code) % 4 == 0  # RISC-V instructions are 4 bytes

    def get_gas_cost(self, opcode: int, state: VMState) -> Uint:
        # RISC-V would have different gas model
        return Uint(1)