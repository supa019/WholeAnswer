"""Use a temporary loopback port to exercise the same CLI over local HTTP."""

import asyncio
import socket

import pytest
import uvicorn

from samples.honest import server
from wholeanswer.cli import parse_args, run


@pytest.mark.anyio
async def test_discover_and_check_local_http(tmp_path, capsys):
    config = tmp_path / "http.toml"
    app = server.streamable_http_app(json_response=True, stateless_http=True)
    local = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
        task = asyncio.create_task(local.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(5):
                while not local.started:
                    await asyncio.sleep(0.01)
            discover = ["discover", "--url", url, "-o", str(config)]
            assert await run(*parse_args(discover)) == 0
            text = config.read_text(encoding="utf-8")
            assert text.count("approved = false") == 4
            config.write_text(text.replace("approved = false", "approved = true"),
                              encoding="utf-8")
            args = ["test", str(config), "--report-dir", str(tmp_path)]
            assert await run(*parse_args(args)) == 0
            assert (tmp_path / "wholeanswer.json").is_file()
            assert (tmp_path / "wholeanswer.html").is_file()
            output = capsys.readouterr().out
            assert "PASS  list_clear" in output and "SKIP  get_status" in output
        finally:
            local.should_exit = True
            await asyncio.wait_for(task, timeout=5)
