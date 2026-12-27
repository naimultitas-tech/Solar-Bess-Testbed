import asyncio
import logging
import struct

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("ZT-Modbus-FW")

# Network Configuration
LISTEN_HOST = "0.0.0.0"
LISTEN_PORT = 5021        # Clients / EMS connect here (IT/OT Boundary)
PLC_HOST = "127.0.0.1"
PLC_PORT = 5020           # Protected Solar-BESS PLC slave port

# Zero-Trust Security Policy
ALLOWED_FUNCTION_CODES = {0x03, 0x06}  # Allow Read Holding (0x03) & Single Write (0x06) only
PROTECTED_READ_ONLY_REGS = {0, 1, 4}   # 40001 (PV), 40002 (SoC), 40005 (Temp) cannot be written
ALLOW_BREAKER_TRIP = False             # Block remote Grid-Tie Breaker open commands (40004 = 0)
SAFE_SETPOINT_MIN = 20                 # Max discharge limit: -30 kW (raw 20)
SAFE_SETPOINT_MAX = 80                 # Max charge limit: +30 kW (raw 80)


def build_modbus_exception(tx_id: int, unit_id: int, func_code: int, exc_code: int = 0x01) -> bytes:
    """Constructs a standard Modbus TCP Exception frame (0x01 = Illegal Function / Policy Denied)."""
    pdu = struct.pack(">BB", func_code | 0x80, exc_code)
    mbap = struct.pack(">HHHB", tx_id, 0x0000, len(pdu) + 1, unit_id)
    return mbap + pdu


def inspect_modbus_request(data: bytes) -> tuple[bool, str, bytes]:
    """
    Inspects Modbus TCP MBAP + PDU payload against Zero-Trust rules.
    Returns: (is_allowed, reason, optional_exception_frame)
    """
    if len(data) < 8:
        return False, "Malformed Modbus TCP frame (< 8 bytes)", b""

    tx_id, proto_id, length, unit_id = struct.unpack(">HHHB", data[:7])
    if proto_id != 0:
        return False, f"Invalid Protocol ID ({proto_id})", b""

    func_code = data[7]

    # Rule 1: Function Code Allow-Listing (Blocks bulk writes 0x10, diagnostics 0x08, etc.)
    if func_code not in ALLOWED_FUNCTION_CODES:
        exc = build_modbus_exception(tx_id, unit_id, func_code, 0x01)
        return False, f"Unauthorized Function Code FC 0x{func_code:02X}", exc

    # Rule 2: Deep Packet Inspection for Write Single Register (FC 0x06)
    if func_code == 0x06:
        if len(data) < 12:
            return False, "Truncated FC 0x06 payload", b""

        reg_addr, reg_val = struct.unpack(">HH", data[8:12])

        # Block writes to read-only sensor telemetry registers
        if reg_addr in PROTECTED_READ_ONLY_REGS:
            exc = build_modbus_exception(tx_id, unit_id, func_code, 0x02)
            return False, f"Write attempt to read-only telemetry register {40001 + reg_addr}", exc

        # Enforce physics-aware BESS charge/discharge setpoint bounds (Register 40003 / offset 2)
        if reg_addr == 2:
            if not (SAFE_SETPOINT_MIN <= reg_val <= SAFE_SETPOINT_MAX):
                kw = reg_val - 50
                exc = build_modbus_exception(tx_id, unit_id, func_code, 0x03)
                return (
                    False,
                    f"Physics Policy Violation: Setpoint {kw:+d}kW exceeds safe envelope (-30kW to +30kW)",
                    exc,
                )

        # Block unauthorized Grid-Tie Breaker trip commands (Register 40004 / offset 3)
        if reg_addr == 3 and reg_val == 0 and not ALLOW_BREAKER_TRIP:
            exc = build_modbus_exception(tx_id, unit_id, func_code, 0x03)
            return False, "Critical Safety Block: Remote Grid-Tie Breaker TRIP denied", exc

    return True, f"Permitted FC 0x{func_code:02X}", b""


async def pipe_plc_to_client(plc_reader: asyncio.StreamReader, client_writer: asyncio.StreamWriter):
    """Forwards legitimate responses from the Solar-BESS PLC back to the client."""
    try:
        while True:
            resp = await plc_reader.read(1024)
            if not resp:
                break
            client_writer.write(resp)
            await client_writer.drain()
    except asyncio.CancelledError:
        pass
    finally:
        client_writer.close()


async def handle_client(client_reader: asyncio.StreamReader, client_writer: asyncio.StreamWriter):
    peer = client_writer.get_extra_info("peername")
    log.info(f"New IT/OT boundary connection from {peer}")

    try:
        plc_reader, plc_writer = await asyncio.open_connection(PLC_HOST, PLC_PORT)
    except Exception as e:
        log.error(f"Cannot reach protected PLC at {PLC_HOST}:{PLC_PORT} -> {e}")
        client_writer.close()
        return

    response_task = asyncio.create_task(pipe_plc_to_client(plc_reader, client_writer))

    try:
        while True:
            data = await client_reader.read(1024)
            if not data:
                break

            allowed, reason, exc_frame = inspect_modbus_request(data)
            if allowed:
                log.info(f"[ALLOW] {peer} -> {reason}")
                plc_writer.write(data)
                await plc_writer.drain()
            else:
                log.warning(f"[BLOCK] {peer} -> {reason}")
                if exc_frame:
                    client_writer.write(exc_frame)
                    await client_writer.drain()
    except asyncio.CancelledError:
        pass
    finally:
        response_task.cancel()
        plc_writer.close()
        client_writer.close()
        log.info(f"Closed connection from {peer}")


async def main():
    server = await asyncio.start_server(handle_client, LISTEN_HOST, LISTEN_PORT)
    log.info(f"Zero-Trust Modbus Firewall active on {LISTEN_HOST}:{LISTEN_PORT} -> {PLC_HOST}:{PLC_PORT}")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Firewall stopped.")
