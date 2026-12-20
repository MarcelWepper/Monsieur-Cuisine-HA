#!/usr/bin/env python3
"""Exercise the Firebase README workflow in a temporary Home Assistant instance."""

import asyncio
from collections import Counter
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "monsieur_cuisine_cloud"
HOST = "127.0.0.1"
AGENT = "conversation.qa_agent"
USERNAME = "qa_owner"
PASSWORD = "qa-fixture-password"
TOKEN = "fixture-household.fixture-connector.fixture-secret"
DEVICE = "fixture-smart"
COMPANION = "fixture-companion"
RELAY_USER = "QA Relay User"
BASE_FLOW = "/api/config/config_entries"


def require(condition, label):
    if not condition:
        raise AssertionError(label)


async def serve(config_dir, ha_port, fixture_port):
    from aiohttp import web
    from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER
    from homeassistant.bootstrap import async_setup_hass
    from homeassistant.components.conversation import ConversationEntity, ConversationResult
    from homeassistant.components.conversation.const import DATA_COMPONENT
    from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
    from homeassistant.core import callback
    from homeassistant.helpers import device_registry as dr, entity_registry as er, intent
    from homeassistant.runner import RuntimeConfig
    from custom_components.monsieur_cuisine_cloud.mcbridge import STATUS_PRIVATE
    from custom_components.monsieur_cuisine_cloud.mcbridge.recipe_requests import RecipeRequests

    counts = Counter()
    jobs = asyncio.Queue()
    completions = {}
    controls = {"recipe_denied": False, "revoke_on_job": False}
    shared_items = []
    polled_cooking = False
    started = asyncio.Event()
    shutdown = asyncio.Event()
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGTERM, shutdown.set)

    def phase(name):
        print(f"Worker phase: {name}", flush=True)

    async def delta(request):
        require(request.headers.get("Authorization") == f"Bearer {TOKEN}", "fixture sync auth")
        body = await request.json()
        counts["delta"] += 1
        if devices := body.get("push", {}).get("devices"):
            require(devices.get("replace") is True, "replace shared devices")
            shared_items[:] = devices["items"]
            counts["device_replace"] += 1
        return web.json_response({"serverTimeMs": int(time.time() * 1000), "pull": {}})

    async def relay(request):
        nonlocal polled_cooking
        require(request.headers.get("Authorization") == f"Bearer {TOKEN}", "fixture relay auth")
        body = await request.json()
        if body["action"] == "complete":
            completions[body.pop("jobId")] = body
            return web.json_response({})
        require(body["action"] == "poll", "relay poll action")
        counts["poll"] += 1
        polled_cooking = "cookingActive" in body and "cooking" in body
        try:
            job = await asyncio.wait_for(jobs.get(), 0.5)
        except TimeoutError:
            return web.json_response({})
        if controls["revoke_on_job"]:
            await hass.auth.async_update_user(relay_user, is_active=False)
        return web.json_response({"job": job})

    fixture = web.Application()
    fixture.router.add_post("/haSyncDelta", delta)
    fixture.router.add_post("/haChatRelay", relay)

    class FixtureAgent(ConversationEntity):
        _attr_name = "QA Agent"
        _attr_has_entity_name = True
        entity_id = AGENT

        @property
        def supported_languages(self):
            return ["en"]

        async def _async_handle_message(self, user_input, chat_log):
            require(user_input.context.user_id == relay_user.id, "chat caller identity")
            counts["chat"] += 1
            reply = intent.IntentResponse(language="en")
            reply.async_set_speech("Fixture chat reply")
            return ConversationResult(response=reply, conversation_id=chat_log.conversation_id)

    service_calls = []

    async def fixture_api(request):
        if not started.is_set():
            raise web.HTTPServiceUnavailable()
        if request.method == "POST":
            body = await request.json()
            entry = hass.config_entries.async_get_entry(body["entry_id"])
            operation = body["operation"]
            if operation == "legacy_no_agent":
                hass.config_entries.async_update_entry(entry, options={
                    **entry.options, "relay_enabled": True, "relay_agent": None,
                    "relay_user": relay_user.id,
                })
            elif operation == "attach_smart":
                require(entry.runtime_data is not None, "Local Kitchen is loaded")
                runtime = entry.runtime_data
                runtime["coordinator"].data["devices"][DEVICE] = {"modelName": "MC3.0"}
                device = dr.async_get(hass).async_get_or_create(
                    config_entry_id=entry.entry_id, identifiers={(DOMAIN, DEVICE)}, name="QA Smart",
                )
                er.async_get(hass).async_get_or_create(
                    "sensor", DOMAIN, f"{DEVICE}_qa_control", device_id=device.id,
                    config_entry=entry, suggested_object_id="qa_smart_control",
                )
                registry = er.async_get(hass)
                own_recipes = registry.async_get_entity_id(
                    "sensor", DOMAIN, f"{entry.entry_id}_own_recipes",
                )
                if own_recipes:
                    registry.async_remove(own_recipes)
                hass.config_entries.async_update_entry(entry, data={
                    **entry.data, "companion_app_id": COMPANION,
                    "smart_pairings": {DEVICE: {"token": "fixture-pairing", "companion_id": COMPANION}},
                })
                requests = RecipeRequests(COMPANION, lambda: None)

                async def connect(device_id, token):
                    require((device_id, token) == (DEVICE, "fixture-pairing"), "fixture pairing")
                    counts["connect"] += 1
                    requests.receive(SimpleNamespace(
                        device_id=DEVICE, event_timestamp=int(time.time() * 1000),
                        app_connecting_id=COMPANION, iot_connection_status="CONNECT",
                    ))

                async def open_recipe(device_id, token, recipe_id, title):
                    require((device_id, token, recipe_id, title) ==
                            (DEVICE, "fixture-pairing", 123, "Fixture recipe"), "Smart open payload")
                    counts["open"] += 1
                    requests.update(DEVICE, "accepted", requests.by_device[DEVICE])

                async def recipe(recipe_id):
                    counts["lookup"] += 1
                    return {
                        "id": recipe_id, "name": "Fixture recipe",
                        "status": STATUS_PRIVATE if controls["recipe_denied"] else "public",
                    }

                async def stop():
                    requests.clear_connections()

                runtime["live"] = SimpleNamespace(recipe_requests=requests, async_stop=stop)
                runtime["client"].get_recipe_for_display = recipe
                runtime["client"].connect_smart = connect
                runtime["client"].open_recipe = open_recipe
            elif operation == "enqueue":
                controls.update(body.get("controls", {}))
                jobs.put_nowait(body["job"])
            else:
                raise AssertionError("Unexpected fixture operation")
            return web.json_response({})
        state = hass.states.get(AGENT)
        entries = hass.config_entries.async_entries(DOMAIN)
        options = entries[0].options if entries else {}
        return web.json_response({
            "counts": counts, "completions": completions, "agent_state": state.state if state else None,
            "user_active": relay_user.is_active, "shared_count": len(shared_items),
            "polled_cooking": polled_cooking, "calls": service_calls,
            "connected": bool(options.get("firebase_sync_url") or options.get("firebase_connector_token")),
            "enabled": options.get("relay_enabled") is True,
            "explicit_agent": bool(options.get("relay_agent")),
        })

    fixture.router.add_route("*", "/fixture", fixture_api)
    runner = web.AppRunner(fixture)
    await runner.setup()
    await web.TCPSite(runner, HOST, fixture_port).start()
    try:
        hass = await async_setup_hass(RuntimeConfig(config_dir=str(config_dir), skip_pip=True))
        require(hass is not None, "HA bootstrap")
        users = {user.name: user for user in await hass.auth.async_get_users()}
        if RELAY_USER not in users:
            owner = await hass.auth.async_create_user("QA Owner", group_ids=[GROUP_ID_ADMIN])
            provider = hass.auth.get_auth_providers("homeassistant")[0]
            await provider.async_add_auth(USERNAME, PASSWORD)
            await hass.auth.async_link_user(
                owner, provider.async_create_credentials({"username": USERNAME}),
            )
            relay_user = await hass.auth.async_create_user(RELAY_USER, group_ids=[GROUP_ID_USER])
        else:
            relay_user = users[RELAY_USER]

        await hass.data[DATA_COMPONENT].async_add_entities([FixtureAgent()])
        hass.states.async_set("light.qa_lamp", "off", {"friendly_name": "QA Lamp"})

        def record_service(event):
            if (event.data["domain"], event.data["service"]) == (DOMAIN, "open_recipe_on_smart"):
                service_calls.append(event.context.user_id == relay_user.id)

        hass.bus.async_listen("call_service", record_service)
        @callback
        def mark_started(event):
            started.set()

        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, mark_started)
        await hass.async_start()
        await shutdown.wait()
        try:
            phase("unloading candidate")
            for entry in hass.config_entries.async_loaded_entries(DOMAIN):
                require(await hass.config_entries.async_unload(entry.entry_id), "candidate unload")
        finally:
            phase("stopping Home Assistant")
            await hass.async_stop()
            phase("Home Assistant stopped")
        return hass.exit_code
    finally:
        phase("closing fixture")
        await runner.cleanup()
        loop.remove_signal_handler(signal.SIGTERM)
        phase("fixture closed")


def unused_port():
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def wait_ready(process, ha_url, fixture_url):
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        require(process.poll() is None, "HA worker exited during startup")
        try:
            with urlopen(ha_url, timeout=1) as response:
                require(response.status == 200, "HA frontend response")
            with urlopen(fixture_url, timeout=1) as response:
                json.load(response)
            return
        except OSError:
            time.sleep(0.25)
    raise AssertionError("HA frontend and fixture did not become ready")


def stop_worker(process, worker_log):
    if process.poll() is None:
        process.send_signal(signal.SIGTERM)
        try:
            process.wait(timeout=240)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise AssertionError("HA worker did not shut down cleanly")
    if process.returncode:
        worker_log.seek(0)
        for line in worker_log:
            fatal = re.fullmatch(r"Fatal Python error: ([A-Za-z ]+)\s*", line)
            frame = re.fullmatch(
                r'\s*File "([^"]+)", line (\d+) in ([\w.<>]+)\s*', line,
            )
            if line.startswith("Worker phase: "):
                print(line.rstrip(), file=sys.stderr)
            elif fatal:
                print(fatal[0].strip(), file=sys.stderr)
            elif frame and process.returncode < 0:
                path, number, function = frame.groups()
                print(f"  {Path(path).name}:{number} in {function}", file=sys.stderr)
    require(process.returncode == 0, f"HA worker exit status {process.returncode}")


def exercise(config, ha_port, fixture_port):
    from playwright.sync_api import sync_playwright

    ha_url = f"http://{HOST}:{ha_port}"
    fixture_url = f"http://{HOST}:{fixture_port}/fixture"
    ha_python = ROOT / ".havenv/bin/python"
    command = [str(ha_python), "-X", "faulthandler", str(Path(__file__).resolve()), "--serve",
               str(config), str(ha_port), str(fixture_port)]

    def launch():
        worker_log.seek(0)
        worker_log.truncate()
        return subprocess.Popen(command, cwd=ROOT, stdout=worker_log, stderr=subprocess.STDOUT)

    with (config / "worker.log").open("w+") as worker_log, sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--disable-background-networking"])
        context = browser.new_context(locale="en-US", service_workers="block")
        context.route("**/*", lambda route: (
            route.continue_() if route.request.url.startswith(ha_url + "/") else route.abort()
        ))
        context.route_web_socket("**/*", lambda route: (
            route.connect_to_server() if route.url == f"ws://{HOST}:{ha_port}/api/websocket" else route.close()
        ))
        page = context.new_page()
        process = launch()

        def report(label):
            print(f"PASS {label}", flush=True)

        def fixture(operation=None, **data):
            if operation:
                response = context.request.post(fixture_url, data={
                    "entry_id": entry_id, "operation": operation, **data,
                })
            else:
                response = context.request.get(fixture_url)
            require(response.ok, "fixture HTTP response")
            return response.json()

        def wait_fixture(predicate, label, timeout=20):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                state = fixture()
                if predicate(state):
                    return state
                time.sleep(0.15)
            raise AssertionError(label)

        def no_poll(label):
            first = fixture()["counts"].get("poll", 0)
            time.sleep(2)
            require(fixture()["counts"].get("poll", 0) == first, label)

        def frontend(*, sign_in=False):
            page.goto(f"{ha_url}/config/integrations/dashboard", wait_until="domcontentloaded")
            if sign_in:
                page.locator('input[autocomplete="username"], input[name="username"]').fill(
                    USERNAME, timeout=30000,
                )
                page.locator('input[autocomplete="current-password"], input[name="password"]').fill(
                    PASSWORD, timeout=30000,
                )
                page.get_by_role("button", name="Log in", exact=True).click(timeout=30000)
            page.wait_for_function(
                "() => { const hass = document.querySelector('home-assistant')?.hass;"
                " return Boolean(hass?.user && hass?.connected); }",
                timeout=30000,
            )

        def confirm_fixture_http():
            promoted = page.evaluate(
                """async () => {
                    const hass = document.querySelector("home-assistant").hass;
                    const config = await hass.callWS({type: "http/config"});
                    if (!config.pending) return false;
                    if (config.active_config_type !== "pending") {
                        throw new Error("Fixture HTTP configuration is pending but inactive");
                    }
                    await hass.callWS({type: "http/config/promote"});
                    return true;
                }""",
            )
            if promoted:
                frontend()
            page.locator("dialog-http-pending-config").wait_for(state="hidden")

        def api(path, body):
            return page.evaluate(
                "([path, body]) => document.querySelector('home-assistant').hass.callApi('POST', path, body)",
                [path.removeprefix("/api/"), body],
            )

        def menu(step):
            flow = api(f"{BASE_FLOW}/options/flow", {"handler": entry_id})
            require(flow["type"] == "menu", "Configure menu")
            path = f"{BASE_FLOW}/options/flow/{flow['flow_id']}"
            form = api(path, {"next_step_id": step})
            require(form["type"] == "form", f"open {step} form")
            return path, form

        def submit(path, body):
            require(api(path, body)["type"] == "create_entry", "options saved")

        def restart():
            nonlocal process
            page.goto("about:blank")
            previous, process = process, None
            stop_worker(previous, worker_log)
            process = launch()
            wait_ready(process, ha_url, fixture_url)
            frontend()
            confirm_fixture_http()

        def check_configure_ui(label, field_label):
            card = page.locator(f'ha-integration-card[data-domain="{DOMAIN}"]')
            card.get_by_role("link").click()
            page.get_by_role("button", name="Configure", exact=True).click()
            page.get_by_text(label, exact=True).click()
            page.get_by_text(field_label, exact=True).first.wait_for()
            frontend()

        def job(job_id, payload, **controls):
            fixture("enqueue", job={"id": job_id, **payload}, controls=controls)
            return wait_fixture(
                lambda state: job_id in state["completions"], f"{job_id} completed",
            )["completions"][job_id]

        try:
            wait_ready(process, ha_url, fixture_url)
            frontend(sign_in=True)
            confirm_fixture_http()
            flow = api(f"{BASE_FLOW}/flow", {"handler": DOMAIN})
            created = api(f"{BASE_FLOW}/flow/{flow['flow_id']}", {"region": "LOCAL"})
            require(created["type"] == "create_entry", "Local Kitchen created")
            entry_id = created["result"]["entry_id"]
            frontend()
            page.locator(f'ha-integration-card[data-domain="{DOMAIN}"]').get_by_role("link").wait_for()
            report("candidate Local Kitchen entry appears in Devices & services")
            check_configure_ui("Primary source & sync", "Advanced")
            check_configure_ui("IHateCooking relay", "Enable relay")
            report("Configure opens Sync and relay forms through the dashboard")

            path, form = menu("sync")
            require(form["step_id"] == "sync", "initial connector setup form")
            submit(path, {"advanced": {
                "firebase_sync_url": f"http://{HOST}:{fixture_port}/haSyncDelta",
                "firebase_connector_token": TOKEN, "sync_firebase_now": True,
            }})
            wait_fixture(lambda state: state["counts"].get("delta", 0), "manual sync request")
            no_poll("default-off relay")
            require(not fixture()["enabled"], "relay defaults off")
            report("connector setup sends sync request while relay stays off")

            path, form = menu("sync")
            require(form["step_id"] == "sync_connected", "connected Sync form")
            submit(path, {"shared_device_ids": ["light.qa_lamp"],
                          "switchable_device_ids": ["light.qa_lamp"]})
            wait_fixture(lambda state: state["shared_count"] == 1, "shared device exported")
            report("Sync exports an explicitly shared device to the fixture")

            path, _ = menu("relay")
            denied = api(path, {"relay_enabled": True})
            require(denied["type"] == "form" and denied.get("errors"), "empty relay identity rejected")
            fixture("legacy_no_agent")
            restart()
            require(fixture()["enabled"] and not fixture()["explicit_agent"], "legacy no-agent state restored")
            no_poll("no default agent fallback after restart")
            report("missing identity rejected and legacy no-agent restart never polls")

            path, form = menu("relay")
            relay_field = next(field for field in form["data_schema"] if field["name"] == "relay_user")
            users = relay_field["selector"]["select"]["options"]
            require([option["label"] for option in users] == [RELAY_USER], "only dedicated user offered")
            require(fixture()["agent_state"] == "unknown", "fresh conversation entity")
            relay_options = {"relay_enabled": True, "relay_agent": AGENT, "relay_user": users[0]["value"]}
            submit(path, relay_options)
            wait_fixture(lambda state: state["counts"].get("poll", 0) > 0,
                         "relay did not poll after saving options")
            path, _ = menu("relay")
            submit(path, {**relay_options, "relay_enabled": False})
            no_poll("relay continued polling after disabling it")
            polls = fixture()["counts"]["poll"]
            path, _ = menu("relay")
            submit(path, relay_options)
            wait_fixture(lambda state: state["counts"]["poll"] > polls,
                         "relay did not resume after re-enabling it")
            report("saving relay options starts, stops and resumes polling without restart")
            fixture("attach_smart")
            chat = {"message": "Fixture message", "uid": "fixture-app-user", "chatId": "fixture-chat"}
            recipe = {"kind": "open_recipe", "recipeId": 123}
            require(job("chat-allowed", chat).get("text") == "Fixture chat reply", "allowed chat")
            require(job("recipe-allowed", recipe).get("text") == "sent", "allowed public recipe")
            require(job("recipe-denied", recipe, recipe_denied=True).get("error") == "failed",
                    "private recipe denied without account read access")
            state = fixture()
            require(state["calls"] == [True, True] and state["counts"]["open"] == 1
                    and state["counts"]["lookup"] == 2, "recipe context and denial side effects")
            require(state["polled_cooking"], "cooking status fields")
            report("fresh explicit agent handles chat and permitted Smart action with dedicated HA context")
            report("private recipe without account read permission produces no second Smart command")

            require(job("chat-revoked", chat, revoke_on_job=True).get("error") == "failed",
                    "in-flight chat denied after account revocation")
            require(not fixture()["user_active"] and fixture()["counts"]["chat"] == 1,
                    "revoked chat never reached agent")
            no_poll("revoked relay stops polling")
            report("account revocation denies queued chat and stops polling")

            path, form = menu("sync")
            require(form["step_id"] == "sync_connected", "disconnect is on connected Sync form")
            submit(path, {"disconnect_firebase": True})
            state = fixture()
            require(not state["connected"] and not state["enabled"] and state["shared_count"] == 0
                    and state["counts"].get("device_replace", 0) > 0, "connector removed and device set cleared")
            path, form = menu("sync")
            require(form["step_id"] == "sync", "connector setup returns after disconnect")
            path, form = menu("relay")
            enabled = next(field for field in form["data_schema"] if field["name"] == "relay_enabled")
            require(enabled.get("default") is False, "relay toggle off after disconnect")
            restart()
            no_poll("disconnected restart does not poll")
            require(fixture()["counts"].get("delta", 0) == 0, "disconnected restart does not sync")
            report("disconnect clears connector and shared devices, restores setup and stops traffic")
        except BaseException:
            try:
                if process is not None:
                    stop_worker(process, worker_log)
            except AssertionError as error:
                print(f"Worker cleanup: {error}", file=sys.stderr)
            raise
        else:
            try:
                page.goto("about:blank")
            finally:
                stop_worker(process, worker_log)
            report("HA worker exited cleanly after SIGTERM")
        finally:
            browser.close()


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--serve":
        from homeassistant.runner import create_event_loop

        config = Path(sys.argv[2])
        sys.path.insert(0, str(config))
        exit_code = asyncio.run(
            serve(config, int(sys.argv[3]), int(sys.argv[4])), loop_factory=create_event_loop,
        )
        print("Worker phase: event loop closed", flush=True)
        if exit_code == 0:
            # The disposable worker has finished cleanup. Avoid the native
            # crash observed during Python module finalization on this host.
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(0)
        raise SystemExit(exit_code)
    try:
        ha_port, fixture_port = unused_port(), unused_port()
        while fixture_port == ha_port:
            fixture_port = unused_port()
    except PermissionError as error:
        raise SystemExit(f"BLOCKED loopback bind on {HOST}: {error}") from None

    with tempfile.TemporaryDirectory(prefix="mc-ha-playwright-") as directory:
        config = Path(directory)
        (config / "configuration.yaml").write_text(
            "homeassistant:\n  name: QA Kitchen\n  latitude: 0\n  longitude: 0\n"
            "  elevation: 0\n  unit_system: metric\n  time_zone: UTC\n  language: en\n"
            f"http:\n  server_host: {HOST}\n  server_port: {ha_port}\n"
            "frontend:\nconfig:\nconversation:\napi:\n", encoding="utf-8",
        )
        (config / ".storage").mkdir()
        (config / ".storage/onboarding").write_text(json.dumps({
            "version": 4, "minor_version": 1, "key": "onboarding",
            "data": {"done": ["user", "core_config", "analytics", "integration"]},
        }), encoding="utf-8")
        shutil.copytree(
            ROOT / "custom_components" / DOMAIN, config / "custom_components" / DOMAIN,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        exercise(config, ha_port, fixture_port)


if __name__ == "__main__":
    main()
