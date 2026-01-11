"""
Virtual Machine Interface for Ethereum.

This module defines abstract interfaces for decoupling the stack-based EVM
from the core smart contract platform, enabling alternative VM implementations
like WASM, RISC-V, or native code execution.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Protocol, Set, Tuple, Type, Union
from dataclasses import dataclass

from ethereum_types.bytes import Bytes, Bytes0, Bytes32
from ethereum_types.numeric import U64, U256, Uint
from ethereum.exceptions import EthereumException


# Type aliases for clarity
Address = bytes  # 20-byte address
Log = Tuple[Address, List[Bytes32], Bytes]  # Simplified log structure
State = Any  # State interface would be defined elsewhere

@dataclass
class VMEnvironment:
    """Environment context for VM execution."""
    state: State
    chain_id: U64
    block_gas_limit: Uint
    block_hashes: List[Bytes32]
    coinbase: Address
    block_number: Uint
    base_fee_per_gas: Uint
    block_time: U256
    prev_randao: Bytes32


@dataclass
class VMMessage:
    """Message/transaction context for VM execution."""
    caller: Address
    target: Union[Bytes0, Address]
    current_target: Address
    gas: Uint
    value: U256
    data: Bytes
    code: Bytes
    depth: Uint
    is_static: bool
    environment: VMEnvironment


class VMState(Protocol):
    """Protocol defining the minimal VM state interface."""
    pc: Uint
    stack: List[U256]
    memory: bytearray
    code: Bytes
    gas_left: Uint
    message: VMMessage
    output: Bytes
    error: Optional[EthereumException]
    logs: Tuple[Log, ...]
    refund_counter: int
    accounts_to_delete: Set[Address]
    return_data: Bytes
    accessed_addresses: Set[Address]
    accessed_storage_keys: Set[Tuple[Address, Bytes32]]


class VMInterface(ABC):
    """
    Abstract base class for virtual machine implementations.

    This interface allows different VM implementations (EVM, WASM, RISC-V, etc.)
    to be plugged into the Ethereum execution environment.
    """

    @abstractmethod
    def execute(self, message: VMMessage) -> VMState:
        """
        Execute code with the given message context.

        Parameters
        ----------
        message : VMMessage
            The execution context including code, gas, caller, etc.

        Returns
        -------
        VMState
            The resulting VM state after execution.
        """
        pass

    @abstractmethod
    def validate_code(self, code: Bytes) -> bool:
        """
        Validate that the code is compatible with this VM.

        Parameters
        ----------
        code : Bytes
            The bytecode to validate.

        Returns
        -------
        bool
            True if the code is valid for this VM.
        """
        pass

    @abstractmethod
    def get_gas_cost(self, opcode: int, state: VMState) -> Uint:
        """
        Calculate gas cost for an operation.

        Parameters
        ----------
        opcode : int
            The operation code.
        state : VMState
            Current VM state for context.

        Returns
        -------
        Uint
            Gas cost of the operation.
        """
        pass


class StackMachineInterface(VMInterface, ABC):
    """
    Interface for stack-based virtual machines.

    Extends VMInterface with stack-specific operations for EVM-like VMs.
    """

    @abstractmethod
    def push(self, state: VMState, value: U256) -> None:
        """Push a value onto the stack."""
        pass

    @abstractmethod
    def pop(self, state: VMState) -> U256:
        """Pop a value from the stack."""
        pass

    @abstractmethod
    def dup(self, state: VMState, position: int) -> None:
        """Duplicate stack item at given position."""
        pass

    @abstractmethod
    def swap(self, state: VMState, position: int) -> None:
        """Swap top stack item with item at given position."""
        pass

    @abstractmethod
    def mload(self, state: VMState, offset: U256) -> U256:
        """Load from memory at given offset."""
        pass

    @abstractmethod
    def mstore(self, state: VMState, offset: U256, value: U256) -> None:
        """Store to memory at given offset."""
        pass

    @abstractmethod
    def mstore8(self, state: VMState, offset: U256, value: U256) -> None:
        """Store single byte to memory at given offset."""
        pass


class VMManager:
    """
    Manager for selecting and coordinating between different VM implementations.
    """

    def __init__(self):
        self._vm_registry: Dict[str, Type[VMInterface]] = {}
        self._default_vm: Optional[Type[VMInterface]] = None

    def register_vm(self, name: str, vm_class: Type[VMInterface]) -> None:
        """
        Register a VM implementation.

        Parameters
        ----------
        name : str
            Identifier for the VM (e.g., "evm", "wasm", "riscv")
        vm_class : Type[VMInterface]
            The VM implementation class.
        """
        self._vm_registry[name] = vm_class

    def get_vm(self, name: str) -> VMInterface:
        """
        Get a VM instance by name.

        Parameters
        ----------
        name : str
            The VM identifier.

        Returns
        -------
        VMInterface
            An instance of the requested VM.

        Raises
        ------
        KeyError
            If no VM is registered with that name.
        """
        if name not in self._vm_registry:
            raise KeyError(f"No VM registered with name '{name}'")
        return self._vm_registry[name]()

    def select_vm_for_code(self, code: Bytes) -> VMInterface:
        """
        Automatically select the appropriate VM for given code.

        Parameters
        ----------
        code : Bytes
            The bytecode to execute.

        Returns
        -------
        VMInterface
            The selected VM instance.
        """
        # Try each registered VM to see which can validate the code
        for name, vm_class in self._vm_registry.items():
            vm = vm_class()
            if vm.validate_code(code):
                return vm

        # Fall back to default VM if available
        if self._default_vm:
            return self._default_vm()

        raise ValueError("No compatible VM found for the given code")