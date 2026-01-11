# VM Interface API Reference

## Core Interfaces

### 1. `VMInterface` (Required for all VMs)
```python
from ethereum.vm_interface import VMInterface

class MyVM(VMInterface):
    # REQUIRED: Execute code and return state
    def execute(self, message: VMMessage) -> VMState:
        pass

    # REQUIRED: Validate code format
    def validate_code(self, code: Bytes) -> bool:
        pass

    # REQUIRED: Get gas cost for operation
    def get_gas_cost(self, opcode: int, state: VMState) -> Uint:
        pass
```

### 2. `StackMachineInterface` (For stack-based VMs)
```python
from ethereum.vm_interface import StackMachineInterface

class MyStackVM(StackMachineInterface):
    # All VMInterface methods PLUS:

    # Stack operations
    def push(self, state: VMState, value: U256) -> None:
        pass

    def pop(self, state: VMState) -> U256:
        pass

    def dup(self, state: VMState, position: int) -> None:
        pass

    def swap(self, state: VMState, position: int) -> None:
        pass

    # Memory operations
    def mload(self, state: VMState, offset: U256) -> U256:
        pass

    def mstore(self, state: VMState, offset: U256, value: U256) -> None:
        pass

    def mstore8(self, state: VMState, offset: U256, value: U256) -> None:
        pass
```

## Data Structures

### `VMMessage` - Execution Context
```python
message = VMMessage(
    caller=Address,           # 20-byte caller address
    target=Union[Bytes0, Address],  # Target address or empty for creation
    current_target=Address,   # Current execution address
    gas=Uint,                 # Gas provided
    value=U256,               # Ether value
    data=Bytes,               # Input data
    code=Bytes,               # Bytecode to execute
    depth=Uint,               # Call depth
    is_static=bool,           # Static call flag
    environment=VMEnvironment, # Execution environment
)
```

### `VMEnvironment` - Blockchain Context
```python
environment = VMEnvironment(
    state=State,              # Current world state
    chain_id=U64,             # Chain ID
    block_gas_limit=Uint,     # Block gas limit
    block_hashes=List[Bytes32], # Recent block hashes
    coinbase=Address,         # Block miner address
    block_number=Uint,        # Current block number
    base_fee_per_gas=Uint,    # Base fee per gas
    block_time=U256,          # Block timestamp
    prev_randao=Bytes32,      # Previous RANDAO value
)
```

### `VMState` - Required State Fields
Your VM state must include these fields (at minimum):
```python
@dataclass
class MyVMState:
    pc: Uint                    # Program counter
    stack: List                 # Execution stack
    memory: bytearray           # Memory space
    code: Bytes                 # Bytecode being executed
    gas_left: Uint              # Remaining gas
    message: VMMessage          # Execution context
    output: Bytes               # Execution output
    error: Optional[Exception]  # Error if any
    logs: Tuple[Log, ...]       # Event logs
    refund_counter: int         # Gas refunds
    accounts_to_delete: Set[Address]  # Self-destructed accounts
    return_data: Bytes          # Return data
    accessed_addresses: Set[Address]  # Accessed addresses
    accessed_storage_keys: Set[Tuple[Address, bytes]]  # Accessed storage
```

## Manager API

### `VMManager` - VM Registration and Selection
```python
from ethereum.vm_interface import VMManager

# Create manager
manager = VMManager()

# Register VMs
manager.register_vm("evm", EVMAdapter)
manager.register_vm("wasm", WASMVM)
manager.register_vm("myvm", MyVM)

# Automatic selection
vm = manager.select_vm_for_code(bytecode)  # Returns appropriate VM instance

# Manual selection
vm = manager.get_vm("evm")  # Get specific VM by name
```

### `VMInterpreter` - High-Level Interface
```python
from ethereum.vm_interpreter import VMInterpreter

# Create interpreter (automatically registers EVM)
interpreter = VMInterpreter()

# Register additional VMs
interpreter.vm_manager.register_vm("myvm", MyVM)

# Process message call
result = interpreter.process_message_call(message)
```

## Convenience Functions

### `execute_with_vm_interface`
```python
from ethereum.vm_interpreter import execute_with_vm_interface

result = execute_with_vm_interface(
    code=bytecode,            # Bytes: Code to execute
    caller=caller_address,    # Address: Caller
    value=U256(0),           # U256: Ether value
    gas=Uint(1000000),       # Uint: Gas limit
    state=state,             # State: World state

    # Optional environment parameters
    chain_id=U64(1),
    block_gas_limit=Uint(30000000),
    coinbase=bytes(20),
    block_number=Uint(0),
    base_fee_per_gas=Uint(0),
    block_time=U256(0),
    prev_randao=bytes(32),
)
```

## Native Contract API

### Implementing Native Contracts
```python
from ethereum.vm_interface import NativeContract

class MyNativeContract(NativeContract):
    def execute(self, caller: Address, value: U256,
                data: Bytes, state: Any) -> Bytes:
        # Your native logic here
        return Bytes(b"result")

    def estimate_gas(self, data: Bytes) -> Uint:
        return Uint(5000)

# Register with NativeContractVM
contract_vm = NativeContractVM()
contract_vm.register_native_contract(
    address=contract_address,
    contract=MyNativeContract()
)
```

## Hybrid VM API

### Extending EVM with Native Operations
```python
from ethereum.vm_interface import NativeExtension

class MyExtension(NativeExtension):
    def execute(self, state: VMState) -> None:
        # Your extension logic
        pass

    def estimate_gas(self, state: VMState) -> Uint:
        return Uint(100)

# Create hybrid VM
hybrid_vm = HybridVM()
hybrid_vm.register_extension(0xFE, MyExtension())
```

## Common Patterns

### 1. Minimal VM Implementation
```python
class MinimalVM(VMInterface):
    def execute(self, message):
        # 1. Create state with required fields
        state = create_state(message)

        # 2. Your execution logic
        try:
            result = your_execution_logic(state)
            state.output = Bytes(result)
        except Exception as e:
            state.error = e

        # 3. Return state
        return state

    def validate_code(self, code):
        return code.startswith(b"MYVM")  # Your magic number

    def get_gas_cost(self, opcode, state):
        return Uint(10)  # Your gas model
```

### 2. Stack-Based VM
```python
class MyStackVM(StackMachineInterface):
    # Implement VMInterface methods
    def execute(self, message):
        # Stack-based execution loop
        while state.pc < len(state.code):
            opcode = state.code[state.pc]
            state.pc += 1

            # Charge gas
            gas_cost = self.get_gas_cost(opcode, state)
            state.gas_left -= gas_cost

            # Execute instruction
            self._execute(opcode, state)
        return state

    # Implement stack operations
    def push(self, state, value):
        state.stack.append(value)

    def pop(self, state):
        return state.stack.pop()

    # ... other stack operations
```

### 3. WASM/RISC-V Integration
```python
class StandardsVM(VMInterface):
    def __init__(self):
        self.runtime = WasmRuntime()  # or RISCV runtime

    def execute(self, message):
        # Parse module
        module = self.runtime.parse(message.code)

        # Execute with runtime
        result = self.runtime.execute(module, message)

        # Convert to VMState
        return create_vm_state(result)

    def validate_code(self, code):
        # Check for standard format
        return self.runtime.validate(code)
```

## Error Handling

### Required Exceptions
```python
class MyVMError(Exception):
    """Base error for your VM."""
    pass

class OutOfGasError(MyVMError):
    pass

class InvalidOpcodeError(MyVMError):
    pass

class StackUnderflowError(MyVMError):
    pass

# Use in execute() method:
try:
    # Your execution
    pass
except MyVMError as e:
    state.error = e
except Exception as e:
    state.error = UnexpectedError(str(e))
```

## Best Practices

1. **Magic Numbers**: Start your bytecode with a unique magic number
2. **Gas Model**: Implement a reasonable gas cost model
3. **Validation**: Strictly validate bytecode format
4. **Error Handling**: Provide clear error messages
5. **State Management**: Ensure all required state fields are set
6. **Testing**: Test with various bytecode inputs
7. **Documentation**: Document your bytecode format and gas costs

## Example Bytecode Formats

### Custom VM Format
```
[4 bytes] Magic number (e.g., "MYVM")
[4 bytes] Version (e.g., 0x00000001)
[...]     Your bytecode instructions
```

### WASM Format
```
[4 bytes] Magic ("\x00asm")
[4 bytes] Version (0x01000000)
[...]     WASM sections
```

### RISC-V Format
```
[4 bytes] Instruction 1
[4 bytes] Instruction 2
[...]     More instructions (always multiple of 4)
```

## Integration Points

1. **Registration**: Register your VM with `VMManager`
2. **Selection**: Ensure `validate_code()` correctly identifies your format
3. **Execution**: Implement `execute()` to handle all execution scenarios
4. **Gas**: Implement `get_gas_cost()` for your operations
5. **State**: Return complete `VMState` from `execute()`

This API allows you to implement any type of VM that can be seamlessly integrated into the Ethereum execution environment.