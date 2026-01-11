#!/usr/bin/env python3
"""
Demonstration of the decoupled VM interface architecture.

This example shows how the new VM interface allows different virtual machine
implementations to be plugged into the Ethereum execution environment.
"""

import sys
from pathlib import Path

# Add the src directory to the path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from ethereum_types.bytes import Bytes
from ethereum_types.numeric import U256, U64, Uint
from ethereum.fork_types import Address
from ethereum.forks.shanghai.state import State

from ethereum.vm_interface import VMManager, VMMessage, VMEnvironment
from ethereum.vm_adapters import EVMAdapter, WASMVM, RISCVVM
from ethereum.vm_interpreter import VMInterpreter, execute_with_vm_interface


def demonstrate_vm_selection():
    """Demonstrate automatic VM selection based on code."""
    print("=== Demonstrating VM Selection ===")

    # Create VM manager
    vm_manager = VMManager()
    vm_manager.register_vm("evm", EVMAdapter)
    vm_manager.register_vm("wasm", WASMVM)
    vm_manager.register_vm("riscv", RISCVVM)

    # Test different code types
    test_cases = [
        ("EVM bytecode", Bytes.fromhex("6001600201")),  # PUSH1 0x01 PUSH1 0x02 ADD
        ("WASM module", Bytes.fromhex("0061736d01000000")),  # WASM magic + version
        ("RISC-V code", Bytes.fromhex("00000013")),  # NOP instruction
        ("Unknown code", Bytes.fromhex("deadbeef")),
    ]

    for name, code in test_cases:
        print(f"\nTesting {name}:")
        print(f"  Code: {code.hex()[:20]}...")

        try:
            vm = vm_manager.select_vm_for_code(code)
            print(f"  Selected VM: {vm.__class__.__name__}")
            print(f"  Valid for this VM: {vm.validate_code(code)}")
        except ValueError as e:
            print(f"  Error: {e}")


def demonstrate_evm_execution():
    """Demonstrate EVM execution through the new interface."""
    print("\n\n=== Demonstrating EVM Execution ===")

    # Simple EVM program: 1 + 2 = 3
    # PUSH1 0x01, PUSH1 0x02, ADD
    evm_code = Bytes.fromhex("6001600201")

    # Create a simple state
    state = State()

    # Create caller address
    caller = Address(b"\x01" * 20)

    print(f"\nExecuting EVM code: {evm_code.hex()}")
    print(f"Caller: {caller.hex()}")

    try:
        # Execute using the convenience function
        result = execute_with_vm_interface(
            code=evm_code,
            caller=caller,
            value=U256(0),
            gas=Uint(1000000),
            state=state,
        )

        print(f"\nExecution result:")
        print(f"  Gas left: {result.gas_left}")
        print(f"  Error: {result.error}")
        print(f"  Output: {result.output.hex() if result.output else 'None'}")

    except Exception as e:
        print(f"Execution failed: {e}")
        import traceback
        traceback.print_exc()


def demonstrate_custom_vm_integration():
    """Demonstrate how to create and integrate a custom VM."""
    print("\n\n=== Demonstrating Custom VM Integration ===")

    from abc import ABC, abstractmethod
    from ethereum.vm_interface import VMInterface

    class SimpleNativeVM(VMInterface):
        """A simple native code VM implementation example."""

        def execute(self, message: VMMessage) -> "VMState":
            """Execute native code."""
            # This would be a real native code execution engine
            # For demonstration, we'll create a mock VM state

            from dataclasses import dataclass
            from typing import List, Optional, Set, Tuple

            @dataclass
            class MockVMState:
                pc: Uint = Uint(0)
                stack: List[U256] = None
                memory: bytearray = bytearray()
                code: Bytes = Bytes(b"")
                gas_left: Uint = message.gas
                message: VMMessage = message
                output: Bytes = Bytes(b"Hello from Native VM!")
                error: Optional[Exception] = None
                logs: Tuple = ()
                refund_counter: int = 0
                accounts_to_delete: Set[Address] = set()
                return_data: Bytes = Bytes(b"")
                accessed_addresses: Set[Address] = set()
                accessed_storage_keys: Set[Tuple[Address, bytes]] = set()

                def __post_init__(self):
                    if self.stack is None:
                        self.stack = []

            # Simulate some gas consumption
            state = MockVMState()
            state.gas_left -= Uint(1000)

            return state

        def validate_code(self, code: Bytes) -> bool:
            """Validate native code format."""
            # Check for a hypothetical native code magic number
            return len(code) >= 4 and code[:4] == b"NATV"

        def get_gas_cost(self, opcode: int, state: "VMState") -> Uint:
            """Get gas cost for native operation."""
            # Simplified gas model for native code
            return Uint(10)

    print("\nCreating and registering custom Native VM...")

    # Create interpreter
    interpreter = VMInterpreter()

    # Register our custom VM
    interpreter.vm_manager.register_vm("native", SimpleNativeVM)

    # Create native code (with our magic number)
    native_code = Bytes(b"NATV" + b"\x00" * 100)  # Native code header

    print(f"Native code sample: {native_code.hex()[:20]}...")
    print(f"Valid for Native VM: {SimpleNativeVM().validate_code(native_code)}")

    # Note: To actually execute this, we'd need to set up the full environment
    print("\nCustom VM integration complete! The Native VM is now registered")
    print("and can be selected automatically for code starting with 'NATV'.")


def main():
    """Run all demonstrations."""
    print("=" * 60)
    print("Decoupled VM Interface Architecture Demonstration")
    print("=" * 60)

    demonstrate_vm_selection()
    demonstrate_evm_execution()
    demonstrate_custom_vm_integration()

    print("\n" + "=" * 60)
    print("Summary:")
    print("-" * 60)
    print("1. The VM interface decouples the stack machine from the core platform")
    print("2. Multiple VM types (EVM, WASM, RISC-V, Native) can coexist")
    print("3. VMs are automatically selected based on code format")
    print("4. New VMs can be added without modifying the core interpreter")
    print("5. The existing EVM implementation works through an adapter")
    print("=" * 60)


if __name__ == "__main__":
    main()