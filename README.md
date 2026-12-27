# Solar-Bess-Testbed
IT/OT security Convergence
Solar-BESS Microgrid IT/OT Security Testbed

A lightweight, Purdue-aligned cyber-physical prototype modeling a 100 kW Solar Photovoltaic (PV) and 64 kWh Battery Energy Storage System (BESS) microgrid over Modbus TCP.
This repository serves as the preliminary proof-of-concept testbed for an MSc by Research proposal at Universiti Tenaga Nasional (UNITEN) focusing on IT/OT convergence, Industrial Control Systems (ICS) security, and zero-trust anomaly detection in distributed energy infrastructure.

1. Testbed Architecture (Purdue Model)

[ Level 3 / IT-OT DMZ ]  --> Passive IDS / Packet Capture (Zeek, Suricata, tcpdump)
         |
  [ IT/OT Boundary ]    --> Zero-Trust Modbus Firewall Proxy (modbus_firewall.py :5021)
         |
[ Level 2 / Microgrid ]  --> SCADA / Energy Management System & Attack Client (ems_and_attack_demo.py)
         |
[ Level 1 / Control ]    --> Modbus TCP Slave Controller (solar_bess_slave.py :5020)
         |
[ Level 0 / Process ]    --> Physics-Based DER Model (PV Array + 64 kWh BESS + Grid Tie)




2. Repository Structure

• solar_bess_slave.py (Level 0 / Level 1): Simulates a 100 kW PV + 64 kWh BESS microgrid PLC over Modbus TCP on port 5020.
• modbus_firewall.py (IT/OT Boundary): Zero-Trust DPI proxy on port 5021 enforcing function-code allow-listing and physics-aware bounds.
• ems_and_attack_demo.py (Level 2): Emulates normal EMS polling (FC 0x03) followed by simulated overcharge and breaker-trip attacks (FC 0x06).
• requirements.txt (Environment): Python dependencies (pymodbus>=3.6.0).
• .devcontainer/devcontainer.json (Cloud Lab): Automated configuration for running the testbed in GitHub Codespaces.


3. Simulated Modbus TCP Register Map

• Register 40001 (Offset 0) — PV Array Active Power (kW): Operates between 0 and 100 kW on a diurnal curve. Enforced as read-only telemetry (FC 0x06 writes blocked).
• Register 40002 (Offset 1) — BESS State of Charge (SoC %): Operates between 20% and 95%. Enforced as read-only telemetry to prevent SoC spoofing.
• Register 40003 (Offset 2) — BESS Charge/Discharge Setpoint: Raw values 0 (-50 kW) to 100 (+50 kW). Bounded by the firewall to a safe envelope (-30 kW to +30 kW); +50 kW overcharge injections are blocked.
• Register 40004 (Offset 3) — Inverter Grid-Tie Breaker: 1 (Closed) or 0 (Open). Remote trip commands (0) are denied by the firewall to prevent unauthorized islanding.
• Register 40005 (Offset 4) — Battery Bank Temperature (°C): Operates between 22°C and 38°C under normal load. Enforced as read-only telemetry to prevent thermal alarm masking.
emo.py

4. Quick Start (GitHub Codespaces or Local Linux)

Step 1: Install Dependencies
            pip install -r requirements.txt

Step 2: Run the 3-Terminal Zero-Trust Demonstration

  Ensure ems_and_attack_demo.py is configured to connect to port 5021 (the Zero-Trust firewall gateway).
          1. Terminal 1 — Start the Protected Solar-BESS PLC (Port 5020): python3 solar_bess_slave.py

Terminal 2 — Start the Zero-Trust Modbus Firewall Proxy (Port 5021): bash python3 modbus_firewall.py
Terminal 3 — Run the EMS Polling & Attack Simulation:bash  python3 ems_and_attack_demo.py


Expected Output

• Phase 1 (FC 0x03 Telemetry Reads): Forwarded smoothly ([ALLOW]) to the PLC.
• Phase 2 (+50 kW Overcharge Injection): Intercepted ([BLOCK] Physics Policy Violation) and rejected with a Modbus Exception frame (0x86).
• Phase 3 (Grid-Tie Breaker Trip): Intercepted ([BLOCK] Critical Safety Block: Remote Grid-Tie Breaker TRIP denied), keeping the microgrid online.

 Step 3: Optional Packet Capture (Wireshark / Zeek):
 bash:  sudo tcpdump -i lo port 5020 or port 5021 -w solar_bess_zerotrust.pcap


