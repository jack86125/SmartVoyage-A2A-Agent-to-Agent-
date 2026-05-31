import subprocess
import sys
import os
import time

os.environ["PYTHONPATH"] = os.path.dirname(os.path.abspath(__file__))
python_exe = sys.executable
base_dir = os.path.dirname(os.path.abspath(__file__))

servers = [
    ("MCP-Ticket (8001)",     os.path.join(base_dir, "mcp_server", "mcp_ticket_server.py")),
    ("MCP-Order (8003)",      os.path.join(base_dir, "mcp_server", "mcp_order_server.py")),
    ("MCP-Weather (8002)",    os.path.join(base_dir, "mcp_server", "mcp_weather_server.py")),
    ("A2A-Weather (5005)",    os.path.join(base_dir, "a2a_server", "weather_server.py")),
    ("A2A-Ticket (5006)",     os.path.join(base_dir, "a2a_server", "ticket_server.py")),
    ("A2A-Order (5007)",      os.path.join(base_dir, "a2a_server", "order_server.py")),
]

processes = []
for name, script in servers:
    print(f"[启动] {name} ...", end=" ", flush=True)
    p = subprocess.Popen(
        [python_exe, script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW
    )
    processes.append((name, p))
    print("OK")
    time.sleep(2)

print()
print("=== 全部 6 个服务已启动 ===")
print("  MCP层:   8001(Ticket)  8002(Weather)  8003(Order)")
print("  A2A层:   5005(Weather) 5006(Ticket)   5007(Order)")
print()
print("按 Enter 键停止所有服务...", end="", flush=True)
input()

print("正在停止所有服务...")
for name, p in processes:
    p.terminate()
    p.wait()
    print(f"  [已停止] {name}")
print("所有服务已停止。")
