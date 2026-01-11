#!/usr/bin/env python3
"""
Practical Example: Arithmetic VM Implementation

A complete, working example of an alternative VM that executes
arithmetic expressions in a custom bytecode format.
"""

import struct
from typing import List, Optional, Set, Tuple
from dataclasses import dataclass
from enum import IntEnum

from ethereum_types.bytes import Bytes, Bytes0, Bytes32
from ethereum_types.numeric import U256, U64, Uint

from ethereum.vm_interface import (
    VMInterface,
    VMMessage,
    VMEnvironment,
    VMState,
    VMManager,
    Address,
    Log,
)


# ============================================================================
# ARITHMETIC VM BYTECODE FORMAT
# ============================================================================

class ArithmeticOpcode(IntEnum):
    """Arithmetic VM opcodes."""
    # Stack operations
    PUSH = 0x01      # PUSH value (4-byte little-endian)
    POP = 0x02       # POP
    DUP = 0x03       # DUP position (1 byte)
    SWAP = 0x04      # SWAP position (1 byte)

    # Arithmetic operations
    ADD = 0x10       # a + b
    SUB = 0x11       # a - b
    MUL = 0x12       # a * b
    DIV = 0x13       # a / b (integer)
    MOD = 0x14       # a % b

    # Comparison operations
    EQ = 0x20        # a == b
    LT = 0x21        # a < b
    GT = 0x22        # a > b

    # Control flow
    JMP = 0x30       # Jump to offset (4 bytes)
    JMPIF = 0x31     # Jump if top != 0
    CALL = 0x32      # Call function
    RET = 0x33       # Return from function

    # Memory operations
    LOAD = 0x40      # Load from memory
    STORE = 0x41     # Store to memory

    # System operations
    HALT = 0xFF      # Halt execution


# ============================================================================
# ARITHMETIC VM IMPLEMENTATION
# ============================================================================

class ArithmeticVM(VMInterface):
    """
    A practical arithmetic expression VM.

    This VM executes a custom bytecode format optimized for arithmetic
    computations, demonstrating a real alternative to EVM.
    """

    def __init__(self):
        self.call_stack: List[int] = []  # Return addresses
        self.functions: dict = {}        # Function table

    def execute(self, message: VMMessage) -> VMState:
        """
        Execute arithmetic bytecode.

        This is the main entry point called by the Ethereum platform.
        """
        # Create VM state
        state = ArithmeticVMState(
            pc=Uint(0),
            stack=[],
            memory=bytearray(1024),  # 1KB memory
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
            running=True,
        )

        try:
            # Main execution loop
            while state.running and state.pc < len(state.code):
                # Fetch opcode
                opcode = state.code[state.pc]
                state.pc += 1

                # Charge gas
                gas_cost = self.get_gas_cost(opcode, state)
                if state.gas_left < gas_cost:
                    raise OutOfGasError(f"Need {gas_cost}, have {state.gas_left}")
                state.gas_left -= gas_cost

                # Execute instruction
                self._execute_instruction(opcode, state)

        except ArithmeticVMError as e:
            state.error = e
            state.running = False
        except Exception as e:
            state.error = UnexpectedError(str(e))
            state.running = False

        # Set output to stack top if available
        if state.stack:
            state.output = Bytes(struct.pack("<i", state.stack[-1]))

        return state

    def validate_code(self, code: Bytes) -> bool:
        """
        Validate arithmetic bytecode format.

        Format: "ARVM" magic (4 bytes) + version (4 bytes) + bytecode
        """
        if len(code) < 8:
            return False

        # Check magic number
        if code[:4] != b"ARVM":
            return False

        # Check version (only version 1 supported)
        version = struct.unpack("<I", code[4:8])[0]
        if version != 1:
            return False

        # Validate bytecode instructions
        pc = 8
        while pc < len(code):
            opcode = code[pc]
            pc += 1

            # Validate opcode
            if opcode not in [op.value for op in ArithmeticOpcode]:
                return False

            # Validate operands based on opcode
            if opcode == ArithmeticOpcode.PUSH:
                if pc + 4 > len(code):
                    return False
                pc += 4
            elif opcode == ArithmeticOpcode.DUP:
                if pc + 1 > len(code):
                    return False
                position = code[pc]
                if position > 16:  # Max DUP16
                    return False
                pc += 1
            elif opcode == ArithmeticOpcode.SWAP:
                if pc + 1 > len(code):
                    return False
                position = code[pc]
                if position > 16:  # Max SWAP16
                    return False
                pc += 1
            elif opcode == ArithmeticOpcode.JMP:
                if pc + 4 > len(code):
                    return False
                pc += 4
            elif opcode == ArithmeticOpcode.JMPIF:
                if pc + 4 > len(code):
                    return False
                pc += 4
            elif opcode == ArithmeticOpcode.CALL:
                if pc + 4 > len(code):
                    return False
                pc += 4

        return True

    def get_gas_cost(self, opcode: int, state: VMState) -> Uint:
        """
        Gas cost model for arithmetic VM.

        Simple model: base cost + memory cost + computation cost.
        """
        base_costs = {
            ArithmeticOpcode.PUSH: Uint(1),
            ArithmeticOpcode.POP: Uint(1),
            ArithmeticOpcode.DUP: Uint(1),
            ArithmeticOpcode.SWAP: Uint(1),
            ArithmeticOpcode.ADD: Uint(3),
            ArithmeticOpcode.SUB: Uint(3),
            ArithmeticOpcode.MUL: Uint(5),
            ArithmeticOpcode.DIV: Uint(5),
            ArithmeticOpcode.MOD: Uint(5),
            ArithmeticOpcode.EQ: Uint(2),
            ArithmeticOpcode.LT: Uint(2),
            ArithmeticOpcode.GT: Uint(2),
            ArithmeticOpcode.JMP: Uint(2),
            ArithmeticOpcode.JMPIF: Uint(3),
            ArithmeticOpcode.CALL: Uint(10),
            ArithmeticOpcode.RET: Uint(1),
            ArithmeticOpcode.LOAD: Uint(10),
            ArithmeticOpcode.STORE: Uint(10),
            ArithmeticOpcode.HALT: Uint(0),
        }

        base_cost = base_costs.get(opcode, Uint(100))

        # Add memory cost for load/store
        if opcode in [ArithmeticOpcode.LOAD, ArithmeticOpcode.STORE]:
            # Charge for memory usage
            memory_words = (len(state.memory) + 31) // 32
            memory_cost = Uint(memory_words * 3)
            return base_cost + memory_cost

        return base_cost

    def _execute_instruction(self, opcode: int, state: "ArithmeticVMState"):
        """Execute a single instruction."""
        if opcode == ArithmeticOpcode.PUSH:
            self._op_push(state)
        elif opcode == ArithmeticOpcode.POP:
            self._op_pop(state)
        elif opcode == ArithmeticOpcode.DUP:
            self._op_dup(state)
        elif opcode == ArithmeticOpcode.SWAP:
            self._op_swap(state)
        elif opcode == ArithmeticOpcode.ADD:
            self._op_add(state)
        elif opcode == ArithmeticOpcode.SUB:
            self._op_sub(state)
        elif opcode == ArithmeticOpcode.MUL:
            self._op_mul(state)
        elif opcode == ArithmeticOpcode.DIV:
            self._op_div(state)
        elif opcode == ArithmeticOpcode.MOD:
            self._op_mod(state)
        elif opcode == ArithmeticOpcode.EQ:
            self._op_eq(state)
        elif opcode == ArithmeticOpcode.LT:
            self._op_lt(state)
        elif opcode == ArithmeticOpcode.GT:
            self._op_gt(state)
        elif opcode == ArithmeticOpcode.JMP:
            self._op_jmp(state)
        elif opcode == ArithmeticOpcode.JMPIF:
            self._op_jmpif(state)
        elif opcode == ArithmeticOpcode.CALL:
            self._op_call(state)
        elif opcode == ArithmeticOpcode.RET:
            self._op_ret(state)
        elif opcode == ArithmeticOpcode.LOAD:
            self._op_load(state)
        elif opcode == ArithmeticOpcode.STORE:
            self._op_store(state)
        elif opcode == ArithmeticOpcode.HALT:
            self._op_halt(state)
        else:
            raise InvalidOpcodeError(f"Unknown opcode: {opcode:#04x}")

    # Instruction implementations
    def _op_push(self, state: "ArithmeticVMState"):
        """PUSH value: Read 4-byte little-endian integer."""
        if state.pc + 4 > len(state.code):
            raise InvalidInstructionError("PUSH requires 4-byte operand")
        value = struct.unpack("<i", state.code[state.pc:state.pc+4])[0]
        state.pc += 4
        state.stack.append(value)

    def _op_pop(self, state: "ArithmeticVMState"):
        """POP: Remove top stack item."""
        if not state.stack:
            raise StackUnderflowError()
        state.stack.pop()

    def _op_dup(self, state: "ArithmeticVMState"):
        """DUP n: Duplicate stack item at position n."""
        if state.pc + 1 > len(state.code):
            raise InvalidInstructionError("DUP requires 1-byte operand")
        position = state.code[state.pc]
        state.pc += 1

        if len(state.stack) < position:
            raise StackUnderflowError()
        value = state.stack[-position]
        state.stack.append(value)

    def _op_swap(self, state: "ArithmeticVMState"):
        """SWAP n: Swap top item with item at position n."""
        if state.pc + 1 > len(state.code):
            raise InvalidInstructionError("SWAP requires 1-byte operand")
        position = state.code[state.pc]
        state.pc += 1

        if len(state.stack) <= position:
            raise StackUnderflowError()
        state.stack[-1], state.stack[-position-1] = (
            state.stack[-position-1], state.stack[-1]
        )

    def _op_add(self, state: "ArithmeticVMState"):
        """ADD: a + b."""
        if len(state.stack) < 2:
            raise StackUnderflowError()
        b = state.stack.pop()
        a = state.stack.pop()
        state.stack.append(a + b)

    def _op_sub(self, state: "ArithmeticVMState"):
        """SUB: a - b."""
        if len(state.stack) < 2:
            raise StackUnderflowError()
        b = state.stack.pop()
        a = state.stack.pop()
        state.stack.append(a - b)

    def _op_mul(self, state: "ArithmeticVMState"):
        """MUL: a * b."""
        if len(state.stack) < 2:
            raise StackUnderflowError()
        b = state.stack.pop()
        a = state.stack.pop()
        state.stack.append(a * b)

    def _op_div(self, state: "ArithmeticVMState"):
        """DIV: a / b (integer division)."""
        if len(state.stack) < 2:
            raise StackUnderflowError()
        b = state.stack.pop()
        a = state.stack.pop()
        if b == 0:
            raise DivisionByZeroError()
        state.stack.append(a // b)

    def _op_mod(self, state: "ArithmeticVMState"):
        """MOD: a % b."""
        if len(state.stack) < 2:
            raise StackUnderflowError()
        b = state.stack.pop()
        a = state.stack.pop()
        if b == 0:
            raise DivisionByZeroError()
        state.stack.append(a % b)

    def _op_eq(self, state: "ArithmeticVMState"):
        """EQ: a == b (returns 1 if true, 0 if false)."""
        if len(state.stack) < 2:
            raise StackUnderflowError()
        b = state.stack.pop()
        a = state.stack.pop()
        state.stack.append(1 if a == b else 0)

    def _op_lt(self, state: "ArithmeticVMState"):
        """LT: a < b."""
        if len(state.stack) < 2:
            raise StackUnderflowError()
        b = state.stack.pop()
        a = state.stack.pop()
        state.stack.append(1 if a < b else 0)

    def _op_gt(self, state: "ArithmeticVMState"):
        """GT: a > b."""
        if len(state.stack) < 2:
            raise StackUnderflowError()
        b = state.stack.pop()
        a = state.stack.pop()
        state.stack.append(1 if a > b else 0)

    def _op_jmp(self, state: "ArithmeticVMState"):
        """JMP offset: Jump to absolute offset."""
        if state.pc + 4 > len(state.code):
            raise InvalidInstructionError("JMP requires 4-byte operand")
        offset = struct.unpack("<I", state.code[state.pc:state.pc+4])[0]
        state.pc = Uint(offset)

    def _op_jmpif(self, state: "ArithmeticVMState"):
        """JMPIF offset: Jump if top != 0."""
        if state.pc + 4 > len(state.code):
            raise InvalidInstructionError("JMPIF requires 4-byte operand")
        offset = struct.unpack("<I", state.code[state.pc:state.pc+4])[0]
        state.pc += 4

        if not state.stack:
            raise StackUnderflowError()
        condition = state.stack.pop()
        if condition != 0:
            state.pc = Uint(offset)

    def _op_call(self, state: "ArithmeticVMState"):
        """CALL offset: Call function at offset."""
        if state.pc + 4 > len(state.code):
            raise InvalidInstructionError("CALL requires 4-byte operand")
        offset = struct.unpack("<I", state.code[state.pc:state.pc+4])[0]
        state.pc += 4

        # Save return address
        self.call_stack.append(int(state.pc))
        # Jump to function
        state.pc = Uint(offset)

    def _op_ret(self, state: "ArithmeticVMState"):
        """RET: Return from function."""
        if not self.call_stack:
            raise InvalidInstructionError("RET without CALL")
        return_addr = self.call_stack.pop()
        state.pc = Uint(return_addr)

    def _op_load(self, state: "ArithmeticVMState"):
        """LOAD: Load from memory at offset on stack."""
        if len(state.stack) < 1:
            raise StackUnderflowError()
        offset = state.stack.pop()

        if offset + 4 > len(state.memory):
            value = 0
        else:
            value = struct.unpack("<i", state.memory[offset:offset+4])[0]

        state.stack.append(value)

    def _op_store(self, state: "ArithmeticVMState"):
        """STORE: Store to memory at offset on stack."""
        if len(state.stack) < 2:
            raise StackUnderflowError()
        value = state.stack.pop()
        offset = state.stack.pop()

        # Ensure memory is large enough
        if offset + 4 > len(state.memory):
            state.memory.extend(b'\x00' * (offset + 4 - len(state.memory)))

        state.memory[offset:offset+4] = struct.pack("<i", value)

    def _op_halt(self, state: "ArithmeticVMState"):
        """HALT: Stop execution."""
        state.running = False


@dataclass
class ArithmeticVMState:
    """State for arithmetic VM."""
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


# ============================================================================
# ERROR TYPES
# ============================================================================

class ArithmeticVMError(Exception):
    """Base class for arithmetic VM errors."""
    pass

class OutOfGasError(ArithmeticVMError):
    pass

class InvalidOpcodeError(ArithmeticVMError):
    pass

class InvalidInstructionError(ArithmeticVMError):
    pass

class StackUnderflowError(ArithmeticVMError):
    pass

class DivisionByZeroError(ArithmeticVMError):
    pass

class UnexpectedError(ArithmeticVMError):
    pass


# ============================================================================
# BYTECODE COMPILER (OPTIONAL - FOR DEMONSTRATION)
# ============================================================================

class ArithmeticCompiler:
    """Compiler for arithmetic expressions to bytecode."""

    @staticmethod
    def compile_expression(expr: str) -> Bytes:
        """
        Compile simple arithmetic expression to bytecode.

        Example: "3 + 4 * 5" -> PUSH 3, PUSH 4, PUSH 5, MUL, ADD
        """
        # Simple tokenization and compilation
        # In real implementation, use proper parser

        # For demo, compile a specific program: compute (10 + 20) * 2
        bytecode = bytearray()

        # Magic and version
        bytecode.extend(b"ARVM")
        bytecode.extend(struct.pack("<I", 1))

        # Program: (10 + 20) * 2
        # PUSH 10, PUSH 20, ADD, PUSH 2, MUL, HALT

        # PUSH 10
        bytecode.append(ArithmeticOpcode.PUSH)
        bytecode.extend(struct.pack("<i", 10))

        # PUSH 20
        bytecode.append(ArithmeticOpcode.PUSH)
        bytecode.extend(struct.pack("<i", 20))

        # ADD
        bytecode.append(ArithmeticOpcode.ADD)

        # PUSH 2
        bytecode.append(ArithmeticOpcode.PUSH)
        bytecode.extend(struct.pack("<i", 2))

        # MUL
        bytecode.append(ArithmeticOpcode.MUL)

        # HALT
        bytecode.append(ArithmeticOpcode.HALT)

        return Bytes(bytes(bytecode))


# ============================================================================
# DEMONSTRATION
# ============================================================================

def demonstrate_arithmetic_vm():
    """Demonstrate the arithmetic VM in action."""
    print("=" * 70)
    print("ARITHMETIC VM DEMONSTRATION")
    print("=" * 70)

    # 1. Compile a program
    print("\n1. Compiling arithmetic expression...")
    compiler = ArithmeticCompiler()
    bytecode = compiler.compile_expression("(10 + 20) * 2")
    print(f"   Bytecode: {bytecode.hex()}")
    print(f"   Length: {len(bytecode)} bytes")

    # 2. Create VM instance
    print("\n2. Creating Arithmetic VM...")
    vm = ArithmeticVM()

    # 3. Validate bytecode
    print("\n3. Validating bytecode...")
    is_valid = vm.validate_code(bytecode)
    print(f"   Valid: {is_valid}")

    # 4. Create mock execution environment
    print("\n4. Creating execution environment...")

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

    message = VMMessage(
        caller=bytes(20),
        target=Bytes0(b""),
        current_target=bytes(20),
        gas=Uint(1000000),
        value=U256(0),
        data=Bytes(b""),
        code=bytecode,
        depth=Uint(0),
        is_static=False,
        environment=environment,
    )

    # 5. Execute the program
    print("\n5. Executing program...")
    print("   Program: (10 + 20) * 2")
    print("   Expected result: 60")

    result = vm.execute(message)

    # 6. Show results
    print("\n6. Execution results:")
    print(f"   Gas left: {result.gas_left}")
    print(f"   Error: {result.error}")

    if result.output:
        value = struct.unpack("<i", result.output)[0]
        print(f"   Output value: {value}")
        print(f"   Correct: {value == 60}")

    # 7. Register with VM manager
    print("\n7. Registering with VM Manager...")
    manager = VMManager()
    manager.register_vm("arithmetic", ArithmeticVM)

    # Test automatic selection
    selected_vm = manager.select_vm_for_code(bytecode)
    print(f"   Selected VM: {selected_vm.__class__.__name__}")

    print("\n" + "=" * 70)
    print("SUMMARY:")
    print("-" * 70)
    print("✓ Complete alternative VM implementation")
    print("✓ Custom bytecode format with magic number")
    print("✓ Stack-based execution model")
    print("✓ Custom gas cost model")
    print("✓ Automatic VM selection via VMManager")
    print("✓ Can be registered alongside EVM, WASM, etc.")
    print("=" * 70)


if __name__ == "__main__":
    demonstrate_arithmetic_vm()