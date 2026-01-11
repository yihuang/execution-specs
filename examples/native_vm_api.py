#!/usr/bin/env python3
"""
API Examples for Native VM and Contract Implementation

This demonstrates how to implement alternative VMs and native contracts
using the decoupled VM interface architecture.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional, Set, Tuple, Dict, Any
import struct

from ethereum_types.bytes import Bytes, Bytes0, Bytes32
from ethereum_types.numeric import U256, U64, Uint

from ethereum.vm_interface import (
    VMInterface,
    StackMachineInterface,
    VMMessage,
    VMEnvironment,
    VMState,
    VMManager,
    Address,
    Log,
)


# ============================================================================
# Example 1: Simple Native VM Implementation
# ============================================================================

class SimpleNativeVM(VMInterface):
    """
    A simple native code VM that executes a custom bytecode format.

    This demonstrates the minimal API required to implement a new VM.
    """

    def __init__(self):
        # Native instruction set
        self.instructions = {
            0x01: self._op_add,
            0x02: self._op_mul,
            0x03: self._op_load,
            0x04: self._op_store,
            0xFF: self._op_halt,
        }

    def execute(self, message: VMMessage) -> VMState:
        """
        Execute native bytecode.

        This is the main entry point that the Ethereum platform calls.
        """
        # Create VM state
        state = NativeVMState(
            pc=Uint(0),
            stack=[],
            memory=bytearray(),
            code=message.code,
            gas_left=message.gas,
            message=message,
            output=Bytes(b""),
            error=None,
            logs=(),
            refund_counter=0,
            accounts_to_delete=set(),
            return_data=Bytes(b""),
            accessed_addresses=set(),
            accessed_storage_keys=set(),
        )

        try:
            # Execute instructions
            while state.pc < len(state.code) and state.running:
                opcode = state.code[state.pc]
                state.pc += 1

                # Charge gas for instruction
                gas_cost = self.get_gas_cost(opcode, state)
                if state.gas_left < gas_cost:
                    raise OutOfGasError(f"Insufficient gas: {state.gas_left} < {gas_cost}")
                state.gas_left -= gas_cost

                # Execute instruction
                if opcode in self.instructions:
                    self.instructions[opcode](state)
                else:
                    raise InvalidOpcodeError(f"Unknown opcode: {opcode:#04x}")

        except NativeVMError as e:
            state.error = e
            state.running = False

        return state

    def validate_code(self, code: Bytes) -> bool:
        """
        Validate native bytecode format.

        The VM manager uses this to auto-select VMs.
        """
        # Check for native VM magic number
        if len(code) < 4:
            return False

        # Native VM magic: "NTVM"
        if code[:4] != b"NTVM":
            return False

        # Check version
        if len(code) >= 8:
            version = struct.unpack("<I", code[4:8])[0]
            if version != 1:
                return False

        return True

    def get_gas_cost(self, opcode: int, state: VMState) -> Uint:
        """
        Get gas cost for a native operation.

        Each VM can have its own gas model.
        """
        gas_costs = {
            0x01: Uint(3),   # ADD
            0x02: Uint(5),   # MUL
            0x03: Uint(10),  # LOAD
            0x04: Uint(10),  # STORE
            0xFF: Uint(0),   # HALT
        }
        return gas_costs.get(opcode, Uint(100))

    # Native instruction implementations
    def _op_add(self, state: "NativeVMState"):
        if len(state.stack) < 2:
            raise StackUnderflowError()
        b = state.stack.pop()
        a = state.stack.pop()
        state.stack.append(a + b)

    def _op_mul(self, state: "NativeVMState"):
        if len(state.stack) < 2:
            raise StackUnderflowError()
        b = state.stack.pop()
        a = state.stack.pop()
        state.stack.append(a * b)

    def _op_load(self, state: "NativeVMState"):
        if len(state.stack) < 1:
            raise StackUnderflowError()
        offset = state.stack.pop()
        if offset >= len(state.memory):
            value = 0
        else:
            # Load 32-bit value
            data = state.memory[offset:offset+4]
            value = struct.unpack("<I", data.ljust(4, b'\x00'))[0]
        state.stack.append(value)

    def _op_store(self, state: "NativeVMState"):
        if len(state.stack) < 2:
            raise StackUnderflowError()
        value = state.stack.pop()
        offset = state.stack.pop()

        # Ensure memory is large enough
        if offset + 4 > len(state.memory):
            state.memory.extend(b'\x00' * (offset + 4 - len(state.memory)))

        # Store 32-bit value
        state.memory[offset:offset+4] = struct.pack("<I", value)

    def _op_halt(self, state: "NativeVMState"):
        state.running = False
        # Set output to stack top if available
        if state.stack:
            state.output = Bytes(struct.pack("<I", state.stack[-1]))


@dataclass
class NativeVMState:
    """State for the native VM."""
    pc: Uint
    stack: List[int]
    memory: bytearray
    code: Bytes
    gas_left: Uint
    message: VMMessage
    output: Bytes
    error: Optional[Exception]
    logs: Tuple[Log, ...]
    refund_counter: int
    accounts_to_delete: Set[Address]
    return_data: Bytes
    accessed_addresses: Set[Address]
    accessed_storage_keys: Set[Tuple[Address, bytes]]
    running: bool = True


# Native VM exceptions
class NativeVMError(Exception):
    pass

class OutOfGasError(NativeVMError):
    pass

class InvalidOpcodeError(NativeVMError):
    pass

class StackUnderflowError(NativeVMError):
    pass


# ============================================================================
# Example 2: WebAssembly VM Implementation
# ============================================================================

class WebAssemblyVM(VMInterface):
    """
    WebAssembly VM implementation.

    This shows how to integrate a standards-based VM like WASM.
    """

    def __init__(self):
        # In a real implementation, this would use a WASM runtime like wasmer
        self.wasm_runtime = None  # Placeholder for WASM runtime

    def execute(self, message: VMMessage) -> VMState:
        """
        Execute WebAssembly module.
        """
        # Create VM state
        state = WasmVMState(
            pc=Uint(0),
            stack=[],
            memory=bytearray(),
            code=message.code,
            gas_left=message.gas,
            message=message,
            output=Bytes(b""),
            error=None,
            logs=(),
            refund_counter=0,
            accounts_to_delete=set(),
            return_data=Bytes(b""),
            accessed_addresses=set(),
            accessed_storage_keys=set(),
        )

        try:
            # Parse WASM module
            module = self._parse_wasm(message.code)

            # Execute start function or exported main
            result = self._execute_wasm(module, message, state)

            state.output = Bytes(str(result).encode())

        except Exception as e:
            state.error = e

        return state

    def validate_code(self, code: Bytes) -> bool:
        """
        Validate WebAssembly binary format.
        """
        # Check WASM magic number and version
        return (len(code) >= 8 and
                code[:4] == b'\x00asm' and
                code[4:8] == b'\x01\x00\x00\x00')

    def get_gas_cost(self, opcode: int, state: VMState) -> Uint:
        """
        WASM gas model based on operation complexity.
        """
        # Simplified gas model for WASM
        gas_costs = {
            # Control instructions
            0x00: Uint(1),  # unreachable
            0x01: Uint(1),  # nop
            0x02: Uint(2),  # block
            0x03: Uint(2),  # loop
            0x04: Uint(2),  # if
            0x05: Uint(1),  # else
            0x0B: Uint(1),  # end
            0x0C: Uint(3),  # br
            0x0D: Uint(3),  # br_if
            0x0E: Uint(10), # br_table
            0x0F: Uint(1),  # return
            0x10: Uint(10), # call
            0x11: Uint(15), # call_indirect

            # Parametric instructions
            0x1A: Uint(1),  # drop
            0x1B: Uint(1),  # select

            # Variable instructions
            0x20: Uint(2),  # local.get
            0x21: Uint(2),  # local.set
            0x22: Uint(2),  # local.tee
            0x23: Uint(5),  # global.get
            0x24: Uint(5),  # global.set

            # Memory instructions
            0x28: Uint(3),  # i32.load
            0x29: Uint(3),  # i64.load
            0x2A: Uint(3),  # f32.load
            0x2B: Uint(3),  # f64.load
            0x2C: Uint(3),  # i32.load8_s
            0x36: Uint(3),  # i32.store
            0x37: Uint(3),  # i64.store
            0x38: Uint(3),  # f32.store
            0x39: Uint(3),  # f64.store
            0x3A: Uint(3),  # i32.store8

            # Numeric instructions
            0x41: Uint(1),  # i32.const
            0x42: Uint(1),  # i64.const
            0x43: Uint(1),  # f32.const
            0x44: Uint(1),  # f64.const
            0x45: Uint(1),  # i32.eqz
            0x46: Uint(1),  # i32.eq
            0x47: Uint(1),  # i32.ne
            0x48: Uint(1),  # i32.lt_s
            0x49: Uint(1),  # i32.lt_u
            0x4A: Uint(1),  # i32.gt_s
            0x4B: Uint(1),  # i32.gt_u
            0x4C: Uint(1),  # i32.le_s
            0x4D: Uint(1),  # i32.le_u
            0x4E: Uint(1),  # i32.ge_s
            0x4F: Uint(1),  # i32.ge_u
            0x6A: Uint(1),  # i32.add
            0x6B: Uint(1),  # i32.sub
            0x6C: Uint(2),  # i32.mul
            0x6D: Uint(2),  # i32.div_s
            0x6E: Uint(2),  # i32.div_u
            0x6F: Uint(2),  # i32.rem_s
            0x70: Uint(2),  # i32.rem_u
            0x71: Uint(1),  # i32.and
            0x72: Uint(1),  # i32.or
            0x73: Uint(1),  # i32.xor
            0x74: Uint(1),  # i32.shl
            0x75: Uint(1),  # i32.shr_s
            0x76: Uint(1),  # i32.shr_u
            0x77: Uint(1),  # i32.rotl
            0x78: Uint(1),  # i32.rotr
        }

        return gas_costs.get(opcode, Uint(10))

    def _parse_wasm(self, code: Bytes) -> Dict:
        """Parse WASM module (simplified)."""
        # In real implementation, use a WASM parser
        return {"module": "parsed", "code": code}

    def _execute_wasm(self, module: Dict, message: VMMessage, state: "WasmVMState") -> Any:
        """Execute WASM module (simplified)."""
        # In real implementation, execute using WASM runtime
        # For demo, return a mock result
        return 42


@dataclass
class WasmVMState:
    """State for WASM VM."""
    pc: Uint
    stack: List[Any]
    memory: bytearray
    code: Bytes
    gas_left: Uint
    message: VMMessage
    output: Bytes
    error: Optional[Exception]
    logs: Tuple[Log, ...]
    refund_counter: int
    accounts_to_delete: Set[Address]
    return_data: Bytes
    accessed_addresses: Set[Address]
    accessed_storage_keys: Set[Tuple[Address, bytes]]


# ============================================================================
# Example 3: Native Contract (Precompiled) Implementation
# ============================================================================

class NativeContractVM(VMInterface):
    """
    VM for executing native contracts (precompiled contracts in native code).

    This allows contracts to be written in native languages (C++, Rust, etc.)
    and executed directly without bytecode interpretation.
    """

    def __init__(self):
        self.native_contracts: Dict[Address, "NativeContract"] = {}

    def execute(self, message: VMMessage) -> VMState:
        """
        Execute native contract.

        The contract address determines which native implementation to use.
        """
        contract_address = message.current_target

        # Create VM state
        state = NativeContractState(
            pc=Uint(0),
            stack=[],
            memory=bytearray(),
            code=message.code,
            gas_left=message.gas,
            message=message,
            output=Bytes(b""),
            error=None,
            logs=(),
            refund_counter=0,
            accounts_to_delete=set(),
            return_data=Bytes(b""),
            accessed_addresses=set(),
            accessed_storage_keys=set(),
        )

        try:
            # Check if contract exists
            if contract_address not in self.native_contracts:
                raise ContractNotFoundError(f"Native contract not found: {contract_address.hex()}")

            contract = self.native_contracts[contract_address]

            # Validate and charge gas
            gas_cost = contract.estimate_gas(message.data)
            if state.gas_left < gas_cost:
                raise OutOfGasError(f"Insufficient gas for native contract: {state.gas_left} < {gas_cost}")
            state.gas_left -= gas_cost

            # Execute native contract
            result = contract.execute(
                caller=message.caller,
                value=message.value,
                data=message.data,
                state=message.environment.state
            )

            state.output = Bytes(result)

        except Exception as e:
            state.error = e

        return state

    def validate_code(self, code: Bytes) -> bool:
        """
        Validate native contract format.

        Native contracts are identified by special markers in code.
        """
        # Native contracts have a specific marker
        return (len(code) >= 8 and
                code[:4] == b"NCNT" and  # Native Contract marker
                code[4:8] == b"\x00\x00\x00\x01")  # Version 1

    def get_gas_cost(self, opcode: int, state: VMState) -> Uint:
        """
        Gas cost for native contract operations.

        Native contracts define their own gas costs.
        """
        # Base cost for native contract call
        return Uint(1000)

    def register_native_contract(self, address: Address, contract: "NativeContract"):
        """Register a native contract implementation."""
        self.native_contracts[address] = contract


class NativeContract(ABC):
    """Abstract base class for native contract implementations."""

    @abstractmethod
    def execute(self, caller: Address, value: U256, data: Bytes, state: Any) -> Bytes:
        """Execute the native contract."""
        pass

    @abstractmethod
    def estimate_gas(self, data: Bytes) -> Uint:
        """Estimate gas cost for execution."""
        pass


@dataclass
class NativeContractState:
    """State for native contract execution."""
    pc: Uint
    stack: List[Any]
    memory: bytearray
    code: Bytes
    gas_left: Uint
    message: VMMessage
    output: Bytes
    error: Optional[Exception]
    logs: Tuple[Log, ...]
    refund_counter: int
    accounts_to_delete: Set[Address]
    return_data: Bytes
    accessed_addresses: Set[Address]
    accessed_storage_keys: Set[Tuple[Address, bytes]]


class ContractNotFoundError(Exception):
    pass


# ============================================================================
# Example 4: Hybrid VM (EVM + Native Extensions)
# ============================================================================

class HybridVM(StackMachineInterface):
    """
    Hybrid VM that can execute both EVM bytecode and native extensions.

    This demonstrates how to extend the EVM with native capabilities.
    """

    def __init__(self):
        # Use EVM adapter for EVM bytecode
        from ethereum.vm_adapters import EVMAdapter
        self.evm_adapter = EVMAdapter()

        # Native extensions registry
        self.native_extensions: Dict[int, "NativeExtension"] = {}

    def execute(self, message: VMMessage) -> VMState:
        """
        Execute hybrid code (EVM bytecode with native extensions).
        """
        # Check if code uses native extensions
        if self._has_native_extensions(message.code):
            return self._execute_hybrid(message)
        else:
            # Fall back to pure EVM
            return self.evm_adapter.execute(message)

    def validate_code(self, code: Bytes) -> bool:
        """
        Validate hybrid bytecode.

        Accepts both EVM bytecode and hybrid bytecode.
        """
        # Accept EVM bytecode
        if self.evm_adapter.validate_code(code):
            return True

        # Check for hybrid markers
        return self._has_native_extensions(code)

    def get_gas_cost(self, opcode: int, state: VMState) -> Uint:
        """
        Gas cost for hybrid operations.
        """
        # Check if it's a native extension opcode
        if opcode in self.native_extensions:
            extension = self.native_extensions[opcode]
            return extension.estimate_gas(state)

        # Otherwise use EVM gas costs
        return self.evm_adapter.get_gas_cost(opcode, state)

    def _has_native_extensions(self, code: Bytes) -> bool:
        """Check if code contains native extension markers."""
        # Look for special extension opcodes
        for byte in code:
            if byte in self.native_extensions:
                return True
        return False

    def _execute_hybrid(self, message: VMMessage) -> VMState:
        """Execute hybrid bytecode."""
        # Start with EVM execution
        state = self.evm_adapter.execute(message)

        # Intercept and handle native extension calls
        # (Simplified - in real implementation, would modify execution loop)

        return state

    def register_extension(self, opcode: int, extension: "NativeExtension"):
        """Register a native extension."""
        self.native_extensions[opcode] = extension

    # StackMachineInterface methods (delegate to EVM adapter)
    def push(self, state: VMState, value: U256) -> None:
        self.evm_adapter.push(state, value)

    def pop(self, state: VMState) -> U256:
        return self.evm_adapter.pop(state)

    def dup(self, state: VMState, position: int) -> None:
        self.evm_adapter.dup(state, position)

    def swap(self, state: VMState, position: int) -> None:
        self.evm_adapter.swap(state, position)

    def mload(self, state: VMState, offset: U256) -> U256:
        return self.evm_adapter.mload(state, offset)

    def mstore(self, state: VMState, offset: U256, value: U256) -> None:
        self.evm_adapter.mstore(state, offset, value)

    def mstore8(self, state: VMState, offset: U256, value: U256) -> None:
        self.evm_adapter.mstore8(state, offset, value)


class NativeExtension(ABC):
    """Native extension for hybrid VM."""

    @abstractmethod
    def execute(self, state: VMState) -> None:
        """Execute the native extension."""
        pass

    @abstractmethod
    def estimate_gas(self, state: VMState) -> Uint:
        """Estimate gas cost."""
        pass


# ============================================================================
# API Usage Examples
# ============================================================================

def demonstrate_api_usage():
    """Show how to use the VM API."""
    print("=== VM API Usage Examples ===\n")

    # 1. Create and register a native VM
    print("1. Registering Native VM:")
    manager = VMManager()
    native_vm = SimpleNativeVM()
    manager.register_vm("native", SimpleNativeVM)

    # Create native bytecode
    native_code = Bytes(b"NTVM" + struct.pack("<I", 1) + b"\x01\x02\xFF")  # ADD, MUL, HALT
    print(f"   Native code: {native_code.hex()}")
    print(f"   Valid: {native_vm.validate_code(native_code)}")

    # 2. Create and register WASM VM
    print("\n2. Registering WASM VM:")
    wasm_vm = WebAssemblyVM()
    manager.register_vm("wasm", WebAssemblyVM)

    wasm_code = Bytes(b'\x00asm\x01\x00\x00\x00')
    print(f"   WASM code: {wasm_code.hex()[:16]}...")
    print(f"   Valid: {wasm_vm.validate_code(wasm_code)}")

    # 3. Create and register native contract VM
    print("\n3. Registering Native Contract VM:")
    contract_vm = NativeContractVM()
    manager.register_vm("native_contract", NativeContractVM)

    # Example native contract implementation
    class SimpleNativeContract(NativeContract):
        def execute(self, caller: Address, value: U256, data: Bytes, state: Any) -> Bytes:
            return Bytes(b"Hello from native contract!")

        def estimate_gas(self, data: Bytes) -> Uint:
            return Uint(5000)

    # Register contract at specific address
    contract_address = bytes.fromhex("00000000000000000000000000000000000000ff")
    contract_vm.register_native_contract(contract_address, SimpleNativeContract())

    # 4. Create hybrid VM
    print("\n4. Creating Hybrid VM:")
    hybrid_vm = HybridVM()

    # Register native extension
    class MathExtension(NativeExtension):
        def execute(self, state: VMState) -> None:
            # Example: square root extension
            if len(state.stack) < 1:
                raise StackUnderflowError()
            value = state.stack.pop()
            import math
            result = int(math.isqrt(value))
            state.stack.append(result)

        def estimate_gas(self, state: VMState) -> Uint:
            return Uint(100)

    hybrid_vm.register_extension(0xFE, MathExtension())

    print("\n✓ All VM APIs demonstrated successfully!")

    # 5. Show automatic VM selection
    print("\n5. Automatic VM Selection:")

    test_codes = [
        ("EVM", Bytes.fromhex("6001600201")),
        ("Native", Bytes(b"NTVM\x01\x00\x00\x00\x01\x02\xFF")),
        ("WASM", Bytes(b'\x00asm\x01\x00\x00\x00')),
        ("Native Contract", Bytes(b"NCNT\x00\x00\x00\x01" + b"\x00" * 100)),
    ]

    for name, code in test_codes:
        try:
            vm = manager.select_vm_for_code(code)
            print(f"   {name:15} -> {vm.__class__.__name__}")
        except ValueError:
            print(f"   {name:15} -> No compatible VM found")


if __name__ == "__main__":
    demonstrate_api_usage()