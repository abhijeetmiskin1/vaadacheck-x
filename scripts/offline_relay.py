"""Expose an internal VaadaCheck Compose project on this host's loopback."""

import argparse
import asyncio
import contextlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def docker(*arguments):
    return subprocess.check_output(["docker", *arguments], text=True).strip()


def offline_container(project):
    endpoint = os.getenv("DOCKER_HOST") or docker(
        "context", "inspect", "--format", "{{.Endpoints.docker.Host}}",
    )
    if not endpoint.startswith(("unix://", "npipe://")):
        raise ValueError("The relay requires a local Docker socket.")
    containers = {}
    network_ids = set()
    for service in ("api", "web"):
        container = docker(
            "compose", "-p", project, "-f", str(ROOT / "docker-compose.yml"),
            "-f", str(ROOT / "compose.offline.yaml"), "ps", "-q", service,
        )
        if not container or "\n" in container:
            raise ValueError(f"Start one offline {service} container for project {project} first.")
        info = json.loads(docker("inspect", container))[0]
        settings = info["NetworkSettings"]
        networks = list(settings["Networks"].values())
        if len(networks) != 1 or any((settings.get("Ports") or {}).values()):
            raise ValueError(f"The {service} container must use only the offline network without published ports.")
        network_ids.add(networks[0]["NetworkID"])
        containers[service] = container
    if len(network_ids) != 1:
        raise ValueError("The API and web containers must share one offline network.")
    network = json.loads(docker("network", "inspect", network_ids.pop()))[0]
    if not network["Internal"] or network["Options"].get(
        "com.docker.network.bridge.gateway_mode_ipv4"
    ) != "isolated":
        raise ValueError("The application's bridge is not isolated.")
    return containers["web"]


async def copy_stream(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()


async def relay_connection(container, reader, writer):
    process = None
    pumps = set()
    try:
        process = await asyncio.create_subprocess_exec(
            "docker", "exec", "-i", container, "busybox", "nc", "-n", "127.0.0.1", "3000",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        upload = asyncio.create_task(copy_stream(reader, process.stdin))
        download = asyncio.create_task(copy_stream(process.stdout, writer))
        pumps = {upload, download}
        done, _ = await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
        for completed in done:
            completed.result()
        if upload in done and download not in done:
            process.stdin.close()
            await asyncio.wait_for(download, timeout=30)
    except (OSError, asyncio.TimeoutError):
        pass
    finally:
        for task in pumps:
            task.cancel()
        await asyncio.gather(*pumps, return_exceptions=True)
        if process is not None:
            if process.stdin is not None:
                process.stdin.close()
            if process.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    process.kill()
            await process.communicate()
        writer.close()
        with contextlib.suppress(OSError):
            await writer.wait_closed()


async def serve(container, port):
    slots = asyncio.Semaphore(24)

    async def handle(reader, writer):
        if slots.locked():
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()
            return
        async with slots:
            await relay_connection(container, reader, writer)

    server = await asyncio.start_server(handle, "127.0.0.1", port)
    bound_port = server.sockets[0].getsockname()[1]
    print(f"VaadaCheck offline on http://127.0.0.1:{bound_port}/", flush=True)
    async with server:
        await server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="vaadacheck-offline")
    parser.add_argument("--port", type=int, default=13015)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    try:
        asyncio.run(serve(offline_container(args.project), args.port))
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Offline relay could not start. {error}\n")


if __name__ == "__main__":
    main()
