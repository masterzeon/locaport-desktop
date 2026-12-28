"""Loca-Port, modified 2026-12-27 under GPLv3. See NOTICE.md."""

import argparse
import atexit
import locale
import logging
import sys
import threading
import webbrowser
from pathlib import Path

import pycountry
import requests
from flask import Flask, jsonify, render_template, request, send_file
from pymobiledevice3.exceptions import (
    DeveloperModeIsNotEnabledError,
    DeviceHasPasscodeSetError,
)
from werkzeug.exceptions import BadRequest
from werkzeug.serving import make_server

if __package__:
    from .devices import DeviceSession, SessionError
else:
    from devices import DeviceSession, SessionError

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR if getattr(sys, "frozen", False) else APP_DIR.parent
APP_VERSION_NUMBER = (ROOT / "CURRENT_VERSION").read_text().splitlines()[0]
app = Flask(__name__, root_path=str(APP_DIR))
logger = logging.getLogger("Loca-Port")
devices = DeviceSession()
atexit.register(devices.shutdown)
server = None
location = None
api_url = "https://projectzerothree.info/api.php?format=json"
api_data = None


def get_user_country():
    language = locale.getlocale()[0] or ""
    country = pycountry.countries.get(alpha_2=language.split("_")[-1].upper())
    return country.name if country else ""


def fetch_api_data(api_url):
    global api_data
    try:
        api_data = requests.get(api_url, timeout=5).json()
        return api_data
    except requests.exceptions.RequestException as e:
        logger.error(f"Error: {e}")
        logger.error(
            "API is unreachable or there was an error during the request"
        )
        logger.error("Sorry - Fuel data is not available")
        return None


@app.route("/api/data/<fuel_type>")
def get_fuel_type_data(fuel_type):
    selected_fuel_region = request.args.get("region", "All")

    if api_data is None and fetch_api_data(api_url) is None:
        logger.error("API Data is none, Fuel data is not available")
        return jsonify({}), 500

    all_region_data = next(
        (
            region["prices"]
            for region in api_data["regions"]
            if region["region"] == selected_fuel_region
        ),
        [],
    )

    selected_data = next(
        (entry for entry in all_region_data if entry["type"] == fuel_type),
        None,
    )

    return jsonify(selected_data)


@app.route("/api/fuel_types")
def get_fuel_types():
    selected_fuel_region = request.args.get("region", "All")

    if api_data is None and fetch_api_data(api_url) is None:
        logger.error("API Data is none, sorry - Fuel data is not available")
        return jsonify({}), 500

    all_region_data = next(
        (
            region["prices"]
            for region in api_data["regions"]
            if region["region"] == selected_fuel_region
        ),
        [],
    )

    fuel_types = {entry["type"] for entry in all_region_data}

    return jsonify(list(fuel_types))


def coordinates(data):
    try:
        lat, lng = data["lat"], data["lng"]
        if isinstance(lat, bool) or isinstance(lng, bool):
            raise TypeError
        lat, lng = float(lat), float(lng)
        if -90 <= lat <= 90 and -180 <= lng <= 180:
            return lat, lng
    except (KeyError, TypeError, ValueError, OverflowError):
        pass
    raise BadRequest(
        "Enter a latitude from -90 to 90 and a longitude from -180 to 180."
    )


@app.errorhandler(BadRequest)
def bad_request(error):
    return jsonify(error=error.description), 400


def device_call(operation, *args, timeout=30):
    try:
        return devices.call(operation, *args, timeout=timeout)
    except DeveloperModeIsNotEnabledError:
        raise
    except DeviceHasPasscodeSetError:
        raise SessionError(
            "Enable Developer Mode in Settings → Privacy & Security."
        ) from None
    except Exception as exc:
        logger.warning(
            "Device operation %s failed: %s", operation.__name__, exc
        )
        raise SessionError(str(exc) or type(exc).__name__) from exc


@app.errorhandler(SessionError)
def device_error(error):
    return jsonify(error=str(error)), 503


@app.get("/list_devices")
def py_list_devices():
    return jsonify(device_call(devices.discover))


@app.post("/setup_wifi")
def setup_wifi():
    data = request.get_json()
    if (
        not isinstance(data, dict)
        or data.get("connType") != "USB"
        or not isinstance(data.get("udid"), str)
        or not data["udid"].strip()
    ):
        raise BadRequest("Select a USB device to set up Wi-Fi.")
    return jsonify(device_call(devices.setup_wifi, data["udid"], timeout=60))


@app.post("/enable_developer_mode")
def enable_developer_mode_route():
    device_call(
        devices.enable_developer_mode,
        request.get_json().get("udid"),
        timeout=120,
    )
    return jsonify(success=True)


@app.post("/connect_device")
def connect_device():
    global location
    location = None
    data = request.get_json()
    try:
        return jsonify(
            device_call(
                devices.connect,
                data.get("udid"),
                data.get("connType"),
                timeout=120,
            )
        )
    except DeveloperModeIsNotEnabledError:
        return jsonify(developer_mode_required=True), 409


@app.post("/update_location")
def update_location():
    global location
    location = coordinates(request.get_json())
    return "Location updated successfully"


@app.post("/set_location")
def set_location():
    # New clients submit the point atomically. Keep the old two-request API
    # working for clients that call /update_location first.
    data = request.get_json() if request.is_json else {}
    point = coordinates(data) if data else location
    if point is None:
        raise BadRequest(
            "Choose a point on the map or enter coordinates first."
        )
    device_call(devices.simulate, *point)
    return "Location set successfully"


@app.post("/stop_location")
def stop_location():
    device_call(devices.clear)
    return "Location cleared successfully"


@app.post("/stop_tunnel")
def stop_tunnel_thread():
    global location
    location = None
    device_call(devices.disconnect)
    return jsonify("Tunnel stopped")


@app.post("/exit")
def exit_app():
    device_call(devices.disconnect)
    if server is not None:
        threading.Thread(target=server.shutdown, daemon=True).start()
    return jsonify(success=True)


@app.get("/license")
def license_text():
    return send_file(ROOT / "LICENSE", mimetype="text/plain")


@app.get("/credits")
def credits():
    return send_file(ROOT / "NOTICE.md", mimetype="text/plain")


@app.get("/faq")
def faq():
    return send_file(ROOT / "FAQ.md", mimetype="text/plain")


@app.get("/")
def index():
    return render_template(
        "map.html",
        user_locale=get_user_country(),
        app_version_num=APP_VERSION_NUMBER,
        app_version_type="fuel",
    )


def main():
    global server
    parser = argparse.ArgumentParser(
        description="Loca-Port desktop location simulator"
    )
    parser.add_argument(
        "--no-browser", action="store_true", help="Skip opening the browser"
    )
    parser.add_argument("--port", type=int, default=54321)
    parser.add_argument("--wifihost", help="Wi-Fi address of a paired device")
    parser.add_argument(
        "--udid", help="Device identifier for paired Wi-Fi discovery"
    )
    args = parser.parse_args()
    devices.host, devices.identifier = args.wifihost, args.udid
    logging.basicConfig(level=logging.INFO)
    with make_server("127.0.0.1", args.port, app, threaded=True) as server:
        url = f"http://127.0.0.1:{server.server_port}"
        logger.info("Loca-Port is running at %s", url)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            devices.shutdown()


if __name__ == "__main__":
    main()
