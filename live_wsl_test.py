
import sys, json, asyncio, traceback
sys.path.insert(0, r'C:/Projects/VM-Harness/src')

from vm_harness.hypervisor.registry import HypervisorRegistry

async def main():
    results = {}
    
    # 1. Create registry and list registered backends
    reg = HypervisorRegistry()
    results["registered"] = reg.list_backends()
    
    # 2. Auto-detect
    detected = await reg.auto_detect()
    results["detected"] = detected
    results["available"] = reg.list_available()
    
    # 3. Get WSL backend
    try:
        wsl = reg.get_backend("wsl")
        results["wsl_backend"] = type(wsl).__name__
    except Exception as e:
        results["wsl_backend"] = f"ERROR: {e}"
        print(json.dumps(results, indent=2, default=str))
        return
    
    # 4. Initialize
    try:
        await wsl.initialize()
        results["initialize"] = "OK"
    except Exception as e:
        results["initialize"] = f"ERROR: {e}"
    
    # 5. List VMs
    try:
        vms = await wsl.list_vms()
        results["list_vms"] = [str(vm) for vm in vms]
    except Exception as e:
        results["list_vms"] = f"ERROR: {e}"
    
    # 6. Find Ubuntu-22.04
    try:
        ubuntu = await wsl.find_vm("Ubuntu-22.04")
        results["find_ubuntu"] = str(ubuntu)
    except Exception as e:
        results["find_ubuntu"] = f"ERROR: {e}"
    
    # 7. Get status (should be Stopped)
    try:
        status = await wsl.get_status("Ubuntu-22.04")
        results["status_before"] = str(status)
    except Exception as e:
        results["status_before"] = f"ERROR: {e}"
    
    # 8. Start Ubuntu-22.04
    try:
        start = await wsl.start_vm("Ubuntu-22.04")
        results["start_ubuntu"] = str(start)
    except Exception as e:
        results["start_ubuntu"] = f"ERROR: {e}"
    
    # 9. Wait for boot
    import time
    time.sleep(5)
    
    # 10. Status after start
    try:
        status = await wsl.get_status("Ubuntu-22.04")
        results["status_after"] = str(status)
    except Exception as e:
        results["status_after"] = f"ERROR: {e}"
    
    # 11. Guest exec
    try:
        exec_result = await wsl.guest_exec("Ubuntu-22.04", "echo", ["hello-from-wsl"], timeout=15)
        results["guest_exec"] = str(exec_result)
    except Exception as e:
        results["guest_exec"] = f"ERROR: {e}"
    
    # 12. Guest info
    try:
        info = await wsl.guest_info("Ubuntu-22.04")
        results["guest_info"] = str(info)[:600]
    except Exception as e:
        results["guest_info"] = f"ERROR: {e}"
    
    # 13. Metrics
    try:
        metrics = await wsl.get_metrics("Ubuntu-22.04")
        results["metrics"] = str(metrics)[:600]
    except Exception as e:
        results["metrics"] = f"ERROR: {e}"
    
    # 14. Display
    try:
        display = await wsl.get_display("Ubuntu-22.04")
        results["display"] = str(display)
    except Exception as e:
        results["display"] = f"ERROR: {e}"
    
    # 15. Network interfaces
    try:
        net = await wsl.list_network_interfaces("Ubuntu-22.04")
        results["network"] = str(net)[:600]
    except Exception as e:
        results["network"] = f"ERROR: {e}"
    
    # 16. Stop
    try:
        stop = await wsl.stop_vm("Ubuntu-22.04")
        results["stop_ubuntu"] = str(stop)
    except Exception as e:
        results["stop_ubuntu"] = f"ERROR: {e}"
    
    print(json.dumps(results, indent=2, default=str))

asyncio.run(main())
