import asyncio
import logging
import math
import time
from pymodbus.datastore import (
    ModbusSequentialDataBlock,
    ModbusServerContext,
    ModbusSlaveContext,
)
from pymodbus.server import StartAsyncTcpServer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("SolarBESS-PLC")

# Holding Register Offsets (0-based index corresponding to 40001 - 40005)
REG_PV_POWER_KW = 0      # 40001: PV Array Active Power (0 to 100 kW)
REG_BESS_SOC = 1         # 40002: BESS State of Charge (0 to 100 %)
REG_BESS_SETPOINT = 2    # 40003: Charge/Discharge Setpoint (offset +50 => 0=-50kW, 50=0kW, 100=+50kW)
REG_BREAKER_STATUS = 3   # 40004: Grid-Tie Breaker (1 = Closed, 0 = Open)
REG_BESS_TEMP_C = 4      # 40005: Battery Bank Temp (deg C)

# Physical System Constants
BESS_CAPACITY_KWH = 64.0
TIME_ACCELERATION = 60.0  # 1 real second = 60 simulated seconds for live demos


async def der_physics_loop(context: ModbusServerContext, slave_id: int = 0x01):
    """Simulates solar irradiance, BESS SoC dynamics, and thermal response."""
    soc = 65.0          # Initial SoC (%)
    temp_c = 26.0       # Initial Battery Temp (C)
    sim_seconds = 0

    while True:
        await asyncio.sleep(1.0)
        sim_seconds += TIME_ACCELERATION

        # Read current registers (function code 3 = Holding Registers)
        store = context[slave_id]
        regs = store.getValues(3, 0, count=5)

        raw_setpoint = regs[REG_BESS_SETPOINT]
        breaker_closed = regs[REG_BREAKER_STATUS] == 1

        # Decode signed setpoint (-50 kW discharge to +50 kW charge)
        setpoint_kw = max(-50.0, min(50.0, float(raw_setpoint - 50)))

        # 1. Diurnal PV generation curve (0 to 100 kW peak)
        hour_of_day = (sim_seconds / 3600.0) % 24.0
        if 6.0 <= hour_of_day <= 18.0:
            pv_kw = 100.0 * math.sin(math.pi * (hour_of_day - 6.0) / 12.0)
        else:
            pv_kw = 0.0

        # 2. BESS SoC calculation (only active if grid-tie breaker is closed)
        active_bess_kw = setpoint_kw if breaker_closed else 0.0
        energy_delta_kwh = active_bess_kw * (TIME_ACCELERATION / 3600.0)
        soc = max(0.0, min(100.0, soc + (energy_delta_kwh / BESS_CAPACITY_KWH) * 100.0))

        # 3. Thermal model (heats up under high C-rate load, cools toward 25C ambient)
        thermal_load = abs(active_bess_kw) * 0.04
        cooling = (temp_c - 25.0) * 0.08
        temp_c = max(20.0, min(85.0, temp_c + thermal_load - cooling))

        # Update holding registers
        store.setValues(REG_PV_POWER_KW, [int(round(pv_kw))])
        store.setValues(REG_BESS_SOC, [int(round(soc))])
        store.setValues(REG_BESS_TEMP_C, [int(round(temp_c))])

        # Flag physically unsafe conditions for IDS / interview demonstration
        alert = ""
        if soc >= 98.0 and active_bess_kw > 0:
            alert = " [!] WARNING: OVERCHARGE CONDITION"
        elif temp_c >= 45.0:
            alert = " [!] WARNING: THERMAL THRESHOLD EXCEEDED"
        elif not breaker_closed:
            alert = " [!] NOTICE: GRID-TIE BREAKER OPEN (ISLANDED)"

        log.info(
            f"SimTime={hour_of_day:05.2f}h | PV={pv_kw:5.1f}kW | "
            f"Setpoint={active_bess_kw:+5.1f}kW | SoC={soc:5.1f}% | "
            f"Temp={temp_c:4.1f}C | Breaker={'CLOSED' if breaker_closed else 'OPEN'}{alert}"
        )


async def main():
    # Initialize registers: PV=0kW, SoC=65%, Setpoint=60 (+10kW charge), Breaker=1 (Closed), Temp=26C
    initial_registers = [0, 65, 60, 1, 26]
    block = ModbusSequentialDataBlock(0, initial_registers)
    store = ModbusSlaveContext(hr=block, zero_mode=True)
    context = ModbusServerContext(slaves={0x01: store}, single=False)

    log.info("Starting Solar-BESS Modbus TCP Slave on 0.0.0.0:5020 (Unit ID: 1)...")
    asyncio.create_task(der_physics_loop(context, slave_id=0x01))
    await StartAsyncTcpServer(context=context, address=("0.0.0.0", 5020))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Simulation stopped.")
