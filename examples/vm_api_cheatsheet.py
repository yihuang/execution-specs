#!/usr/bin/env python3
"""
VM API Cheatsheet - Quick Reference for Implementing Alternative VMs

This shows the exact API calls needed to implement and use alternative VMs.
"""

from typing import List, Optional, Set, Tuple
from dataclasses import dataclass
from abc import ABC, abstractmethod

from ethereum_types.bytes import Bytes
from ethereum_types.numeric import U256, Uint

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
# MINIMAL VM IMPLEMENTATION TEMPLATE
# ============================================================================

class MinimalVM(VMInterface):
    """
    Minimal template for implementing a new VM.

    Only 3 methods are required!
    """

    def execute(self, message: VMMessage) -> VMState:
        """
        REQUIRED: Execute code and return VM state.

        Parameters:
        - message: Contains code, gas, caller, value, environment

        Returns:
        - VMState: Must include at least gas_left, output, error
        """
        # 1. Create your VM state
        state = MyVMState(
            pc=Uint(0),
            stack=[],  # If your VM uses a stack
            memory=bytearray(),  # If your VM has memory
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

        # 2. Execute your bytecode
        try:
            # Your execution logic here
            result = self._my_execute_logic(state)
            state.output = Bytes(str(result).encode())

        except Exception as e:
            state.error = e

        # 3. Return the state
        return state

    def validate_code(self, code: Bytes) -> bool:
        """
        REQUIRED: Validate if code is compatible with this VM.

        Used by VMManager for automatic VM selection.
        """
        # Check for your VM's magic number or format
        return (len(code) >= 4 and
                code[:4] == b"MYVM")  # Your VM's magic number

    def get_gas_cost(self, opcode: int, state: VMState) -> Uint:
        """
        REQUIRED: Return gas cost for an operation.

        Can be simple or complex based on your VM's gas model.
        """
        # Simple fixed gas model
        gas_costs = {
            0x01: Uint(10),  # Your operation 1
            0x02: Uint(20),  # Your operation 2
            0x03: Uint(30),  # Your operation 3
        }
        return gas_costs.get(opcode, Uint(100))

    # Your VM's internal logic
    def _my_execute_logic(self, state: "MyVMState") -> int:
        """Your VM's execution logic."""
        return 42  # Example result


@dataclass
class MyVMState:
    """Your VM's state - must match VMState protocol."""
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


# ============================================================================
# STACK-BASED VM IMPLEMENTATION TEMPLATE
# ============================================================================

class MyStackVM(StackMachineInterface):
    """
    Template for stack-based VMs (like EVM but different).

    Requires implementing stack operations in addition to VMInterface.
    """

    def execute(self, message: VMMessage) -> VMState:
        """Same as MinimalVM but with stack-based execution."""
        state = MyStackVMState(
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

        # Stack-based execution loop
        while state.pc < len(state.code):
            opcode = state.code[state.pc]
            state.pc += 1

            # Charge gas
            gas_cost = self.get_gas_cost(opcode, state)
            state.gas_left -= gas_cost

            # Execute based on opcode
            if opcode == 0x01:
                self.push(state, U256(1))
            elif opcode == 0x02:
                value = self.pop(state)
                self.push(state, value * 2)
            elif opcode == 0xFF:
                break

        return state

    def validate_code(self, code: Bytes) -> bool:
        return code[:4] == b"STVM"  # Stack VM magic

    def get_gas_cost(self, opcode: int, state: VMState) -> Uint:
        return Uint(10)  # Fixed cost for simplicity

    # StackMachineInterface methods (REQUIRED for stack-based VMs)
    def push(self, state: VMState, value: U256) -> None:
        """Push value onto stack."""
        state.stack.append(value)

    def pop(self, state: VMState) -> U256:
        """Pop value from stack."""
        if not state.stack:
            raise StackUnderflowError()
        return state.stack.pop()

    def dup(self, state: VMState, position: int) -> None:
        """Duplicate stack item at position."""
        if len(state.stack) < position:
            raise StackUnderflowError()
        value = state.stack[-position]
        state.stack.append(value)

    def swap(self, state: VMState, position: int) -> None:
        """Swap top item with item at position."""
        if len(state.stack) <= position:
            raise StackUnderflowError()
        state.stack[-1], state.stack[-position-1] = (
            state.stack[-position-1], state.stack[-1]
        )

    def mload(self, state: VMState, offset: U256) -> U256:
        """Load from memory."""
        if offset >= len(state.memory):
            return U256(0)
        # Simplified - load 32 bytes
        data = state.memory[offset:offset+32]
        return U256(int.from_bytes(data.ljust(32, b'\x00'), 'big'))

    def mstore(self, state: VMState, offset: U256, value: U256) -> None:
        """Store to memory."""
        # Ensure memory is large enough
        if offset + 32 > len(state.memory):
            state.memory.extend(b'\x00' * (offset + 32 - len(state.memory)))

        # Store 32 bytes
        state.memory[offset:offset+32] = value.to_bytes(32, 'big')

    def mstore8(self, state: VMState, offset: U256, value: U256) -> None:
        """Store single byte to memory."""
        if offset >= len(state.memory):
            state.memory.extend(b'\x00' * (offset + 1 - len(state.memory)))

        state.memory[offset] = value & 0xFF


@dataclass
class MyStackVMState:
    """State for stack-based VM."""
    pc: Uint
    stack: List[U256]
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


class StackUnderflowError(Exception):
    pass


# ============================================================================
# API USAGE EXAMPLES
# ============================================================================

def demonstrate_api_calls():
    """Show exact API calls for common tasks."""

    print("=" * 70)
    print("VM IMPLEMENTATION API CHEATSHEET")
    print("=" * 70)

    print("\n1. IMPLEMENTING A NEW VM:")
    print("   " + "-" * 60)
    print("   class MyVM(VMInterface):")
    print("       def execute(self, message: VMMessage) -> VMState:")
    print("           # Create state with required fields")
    print("           state = VMState(...)")
    print("           # Your execution logic")
    print("           return state")
    print("       ")
    print("       def validate_code(self, code: Bytes) -> bool:")
    print("           # Return True if code is compatible")
    print("           return code.startswith(b'MYVM')")
    print("       ")
    print("       def get_gas_cost(self, opcode: int, state: VMState) -> Uint:")
    print("           # Your gas model")
    print("           return Uint(10)")

    print("\n2. REGISTERING YOUR VM:")
    print("   " + "-" * 60)
    print("   from ethereum.vm_interface import VMManager")
    print("   from my_vm import MyVM")
    print("   ")
    print("   manager = VMManager()")
    print("   manager.register_vm('myvm', MyVM)  # Register by name")
    print("   ")
    print("   # Or use with interpreter:")
    print("   from ethereum.vm_interpreter import VMInterpreter")
    print("   interpreter = VMInterpreter()")
    print("   interpreter.vm_manager.register_vm('myvm', MyVM)")

    print("\n3. AUTOMATIC VM SELECTION:")
    print("   " + "-" * 60)
    print("   # Manager selects VM based on code format")
    print("   code = Bytes(b'MYVM\\x01\\x02\\x03')  # Your VM's format")
    print("   vm = manager.select_vm_for_code(code)")
    print("   print(f'Selected: {vm.__class__.__name__}')")
    print("   ")
    print("   # Check if code is valid for a specific VM")
    print("   my_vm = MyVM()")
    print("   is_valid = my_vm.validate_code(code)")

    print("\n4. EXECUTING CODE:")
    print("   " + "-" * 60)
    print("   # Create execution environment")
    print("   environment = VMEnvironment(")
    print("       state=state,")
    print("       chain_id=U64(1),")
    print("       block_gas_limit=Uint(30000000),")
    print("       # ... other parameters")
    print("   )")
    print("   ")
    print("   # Create message")
    print("   message = VMMessage(")
    print("       caller=caller_address,")
    print("       target=Bytes0(b''),  # Contract creation")
    print("       current_target=contract_address,")
    print("       gas=Uint(1000000),")
    print("       value=U256(0),")
    print("       data=Bytes(b''),")
    print("       code=bytecode,")
    print("       depth=Uint(0),")
    print("       is_static=False,")
    print("       environment=environment,")
    print("   )")
    print("   ")
    print("   # Execute")
    print("   result = vm.execute(message)")
    print("   print(f'Gas left: {result.gas_left}')")
    print("   print(f'Output: {result.output.hex()}')")
    print("   print(f'Error: {result.error}')")

    print("\n5. USING THE CONVENIENCE FUNCTION:")
    print("   " + "-" * 60)
    print("   from ethereum.vm_interpreter import execute_with_vm_interface")
    print("   ")
    print("   result = execute_with_vm_interface(")
    print("       code=bytecode,")
    print("       caller=caller_address,")
    print("       value=U256(0),")
    print("       gas=Uint(1000000),")
    print("       state=state,")
    print("       # Optional environment parameters")
    print("       chain_id=U64(1),")
    print("       coinbase=bytes(20),")
    print("   )")

    print("\n6. NATIVE CONTRACT IMPLEMENTATION:")
    print("   " + "-" * 60)
    print("   class MyNativeContract:")
    print("       def execute(self, caller, value, data, state):")
    print("           # Your native logic (C++, Rust, etc.)")
    print("           return Bytes(b'result')")
    print("       ")
    print("       def estimate_gas(self, data):")
    print("           return Uint(5000)")
    print("   ")
    print("   # Register with native contract VM")
    print("   contract_vm = NativeContractVM()")
    print("   contract_vm.register_native_contract(")
    print("       address=contract_address,")
    print("       contract=MyNativeContract()")
    print("   )")

    print("\n7. HYBRID VM (EVM + EXTENSIONS):")
    print("   " + "-" * 60)
    print("   class MyExtension:")
    print("       def execute(self, state):")
    print("           # Your extension logic")
    print("           pass")
    print("       ")
    print("       def estimate_gas(self, state):")
    print("           return Uint(100)")
    print("   ")
    print("   hybrid_vm = HybridVM()")
    print("   hybrid_vm.register_extension(0xFE, MyExtension())")

    print("\n8. STATE MANAGEMENT:")
    print("   " + "-" * 60)
    print("   # Your VM state must include these fields (at minimum):")
    print("   class MyVMState:")
    print("       pc: Uint                    # Program counter")
    print("       stack: List                 # Execution stack")
    print("       memory: bytearray           # Memory space")
    print("       code: Bytes                 # Bytecode being executed")
    print("       gas_left: Uint              # Remaining gas")
    print("       message: VMMessage          # Execution context")
    print("       output: Bytes               # Execution output")
    print("       error: Optional[Exception]  # Error if any")
    print("       logs: Tuple[Log, ...]       # Event logs")
    print("       refund_counter: int         # Gas refunds")
    print("       accounts_to_delete: Set[Address]  # Self-destructed")
    print("       # ... other required fields")

    print("\n" + "=" * 70)
    print("KEY POINTS:")
    print("-" * 70)
    print("1. Only 3 methods required: execute(), validate_code(), get_gas_cost()")
    print("2. Stack-based VMs need 10 methods (7 stack operations)")
    print("3. VMManager handles automatic VM selection")
    print("4. Backward compatible - existing EVM works via EVMAdapter")
    print("5. Each VM can have its own gas model and validation")
    print("6. Native contracts can be written in any language")
    print("7. Hybrid VMs allow gradual migration")
    print("=" * 70)


def quick_start_example():
    """Minimal working example."""
    print("\n\nQUICK START - IMPLEMENT A SIMPLE VM IN 10 LINES:")
    print("=" * 70)

    print("""
from ethereum.vm_interface import VMInterface
from ethereum_types.bytes import Bytes
from ethereum_types.numeric import Uint

class QuickVM(VMInterface):
    def execute(self, message):
        # Return successful execution with "Hello World"
        from dataclasses import make_dataclass
        fields = {'gas_left': message.gas - Uint(1000),
                  'output': Bytes(b'Hello World'),
                  'error': None}
        # Add other required fields...
        return type('QuickState', (), fields)()

    def validate_code(self, code):
        return code.startswith(b'QUICK')

    def get_gas_cost(self, opcode, state):
        return Uint(10)

# Register and use:
from ethereum.vm_interface import VMManager
manager = VMManager()
manager.register_vm('quick', QuickVM)
    """)

    print("=" * 70)


if __name__ == "__main__":
    demonstrate_api_calls()
    quick_start_example()