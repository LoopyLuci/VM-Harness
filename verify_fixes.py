
import sys, json, asyncio
sys.path.insert(0, r'C:/Projects/VM-Harness/src')

from vm_harness.hypervisor.registry import HypervisorRegistry

async def main():
    results = {}
    reg = HypervisorRegistry()
    await reg.auto_detect()
    wsl = reg.get_backend("wsl")
    await wsl.initialize()
    
    # Start if stopped
    status = await wsl.get_status("Ubuntu-22.04")
    if str(status.state).find("STOPPED") >= 0:
        await wsl.start_vm("Ubuntu-22.04")
        import time; time.sleep(4)
    
    # Display (previously: NameError DisplayType)
    try:
        display = await wsl.get_display("Ubuntu-22.04")
        results["display"] = str(display)
    except Exception as e:
        results["display"] = f"ERROR: {type(e).__name__}: {e}"
    
    # Network (previously: NameError NetworkMode)
    try:
        net = await wsl.list_network_interfaces("Ubuntu-22.04")
        results["network"] = str(net)
    except Exception as e:
        results["network"] = f"ERROR: {type(e).__name__}: {e}"
    
    # Also verify VMDisplayType.RDP is usable
    try:
        from vm_harness.hypervisor.backend import VMDisplayType
        results["rdp_enum"] = f"VMDisplayType.RDP = {VMDisplayType.RDP.value}"
    except Exception as e:
        results["rdp_enum"] = f"ERROR: {e}"
    
    print(json.dumps(results, indent=2, default=str))

asyncio.run(main())
