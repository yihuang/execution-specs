#!/usr/bin/env python3
"""
Basic test for the VM interface architecture.

This test verifies that the core components work together correctly.
"""

import sys
from pathlib import Path

# Add the src directory to the path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from ethereum_types.bytes import Bytes
from ethereum_types.numeric import U256, Uint

from ethereum.vm_interface import VMManager, VMInterface, VMMessage, VMEnvironment
from ethereum.vm_adapters import EVMAdapter, WASMVM, RISCVVM


def test_vm_manager():
    """Test VM manager registration and selection."""
    print("Testing VM Manager...")

    manager = VMManager()

    # Register VMs
    manager.register_vm("evm", EVMAdapter)
    manager.register_vm("wasm", WASMVM)
    manager.register_vm("riscv", RISCVVM)

    # Test EVM code selection
    evm_code = Bytes.fromhex("6001")  # PUSH1 0x01
    evm = manager.select_vm_for_code(evm_code)
    assert isinstance(evm, EVMAdapter)
    print("  ✓ EVM selected for EVM bytecode")

    # Test WASM code selection
    wasm_code = Bytes.fromhex("0061736d01000000")  # WASM magic
    wasm = manager.select_vm_for_code(wasm_code)
    assert isinstance(wasm, WASMVM)
    print("  ✓ WASM VM selected for WASM code")

    # Test RISC-V code selection
    riscv_code = Bytes.fromhex("00000013")  # NOP
    riscv = manager.select_vm_for_code(riscv_code)
    assert isinstance(riscv, RISCVVM)
    print("  ✓ RISC-V VM selected for RISC-V code")

    print("  ✓ All VM manager tests passed")


def test_vm_validation():
    """Test VM code validation."""
    print("\nTesting VM Validation...")

    evm = EVMAdapter()
    wasm = WASMVM()
    riscv = RISCVVM()

    # Test EVM validation
    valid_evm = Bytes.fromhex("6001600201")  # PUSH1 0x01 PUSH1 0x02 ADD
    invalid_evm = Bytes.fromhex("EF")  # Invalid contract prefix

    assert evm.validate_code(valid_evm) == True
    assert evm.validate_code(invalid_evm) == False
    print("  ✓ EVM validation works")

    # Test WASM validation
    valid_wasm = Bytes.fromhex("0061736d01000000")
    invalid_wasm = Bytes.fromhex("deadbeef")

    assert wasm.validate_code(valid_wasm) == True
    assert wasm.validate_code(invalid_wasm) == False
    print("  ✓ WASM validation works")

    # Test RISC-V validation
    valid_riscv = Bytes.fromhex("0000001300000013")  # Multiple NOPs
    invalid_riscv = Bytes.fromhex("000000")  # Not multiple of 4

    assert riscv.validate_code(valid_riscv) == True
    assert riscv.validate_code(invalid_riscv) == False
    print("  ✓ RISC-V validation works")

    print("  ✓ All validation tests passed")


def test_interface_compliance():
    """Test that all VMs implement the required interface."""
    print("\nTesting Interface Compliance...")

    # Test that EVMAdapter implements VMInterface
    evm = EVMAdapter()
    assert isinstance(evm, VMInterface)
    print("  ✓ EVMAdapter implements VMInterface")

    # Test that it implements StackMachineInterface methods
    from ethereum.vm_interface import StackMachineInterface
    assert isinstance(evm, StackMachineInterface)

    # Check for required methods
    required_methods = ['execute', 'validate_code', 'get_gas_cost']
    for method in required_methods:
        assert hasattr(evm, method)
        assert callable(getattr(evm, method))

    print("  ✓ EVMAdapter has all required methods")

    # Test stack machine methods
    stack_methods = ['push', 'pop', 'dup', 'swap', 'mload', 'mstore', 'mstore8']
    for method in stack_methods:
        assert hasattr(evm, method)
        assert callable(getattr(evm, method))

    print("  ✓ EVMAdapter has all stack machine methods")

    print("  ✓ All interface compliance tests passed")


def test_message_structure():
    """Test VMMessage and VMEnvironment structures."""
    print("\nTesting Message Structure...")

    # Create a mock environment
    class MockState:
        pass

    environment = VMEnvironment(
        state=MockState(),
        chain_id=U64(1),
        block_gas_limit=Uint(30000000),
        block_hashes=[],
        coinbase=bytes(20),
        block_number=Uint(0),
        base_fee_per_gas=Uint(0),
        block_time=U256(0),
        prev_randao=bytes(32),
    )

    # Create a message
    message = VMMessage(
        caller=bytes(20),
        target=bytes(0),  # Bytes0 for contract creation
        current_target=bytes(20),
        gas=Uint(1000000),
        value=U256(0),
        data=Bytes(b""),
        code=Bytes(b"\x60\x01"),  # PUSH1 0x01
        depth=Uint(0),
        is_static=False,
        environment=environment,
    )

    # Verify message structure
    assert isinstance(message.caller, bytes)
    assert len(message.caller) == 20
    assert isinstance(message.gas, Uint)
    assert isinstance(message.value, U256)
    assert isinstance(message.code, Bytes)
    assert isinstance(message.depth, Uint)
    assert isinstance(message.is_static, bool)
    assert isinstance(message.environment, VMEnvironment)

    print("  ✓ VMMessage structure is correct")
    print("  ✓ VMEnvironment structure is correct")

    print("  ✓ All message structure tests passed")


def main():
    """Run all tests."""
    print("=" * 60)
    print("VM Interface Architecture Tests")
    print("=" * 60)

    try:
        test_vm_manager()
        test_vm_validation()
        test_interface_compliance()
        test_message_structure()

        print("\n" + "=" * 60)
        print("All tests passed! ✓")
        print("=" * 60)

    except AssertionError as e:
        print(f"\nTest failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        print(f"\nUnexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()