"""LocaPort, modified 2026-12-28 under GPLv3. See NOTICE.md."""

import argparse
import csv
import locale
import logging
import re
import sys

import pycountry
import requests
from flask import Flask, jsonify, render_template, request, send_file
from markdown_it import MarkdownIt
from pymobiledevice3.exceptions import (
    DeveloperModeIsNotEnabledError,
    DeviceHasPasscodeSetError,
    PairingDialogResponsePendingError,
    PasscodeRequiredError,
    PasswordRequiredError,
)
from werkzeug.exceptions import BadRequest

if __package__:
    from . import desktop, fuel, fuel_money, station_search, stations
    from .app_info import APP_DIR, APP_VERSION_NUMBER, GEOCODER_HOST, ROOT
    from .devices import DeviceSession, SessionChanged, SessionError
    from .transport import CSV_LIMIT, JSON_LIMIT, SESSION_HEADER
else:
    import desktop
    import fuel
    import fuel_money
    import station_search
    import stations
    from app_info import APP_DIR, APP_VERSION_NUMBER, GEOCODER_HOST, ROOT
    from devices import DeviceSession, SessionChanged, SessionError
    from transport import CSV_LIMIT, JSON_LIMIT, SESSION_HEADER

app = Flask(__name__, root_path=str(APP_DIR))
app.config.update(
    TRUSTED_HOSTS=["localhost", "127.0.0.1"], MAX_CONTENT_LENGTH=JSON_LIMIT
)
logger = logging.getLogger("LocaPort")
devices = DeviceSession()
location = None


@app.before_request
def local_requests_only():
    # Defense in depth when serving the same templates in browser tests.
    if request.endpoint in (
        "index",
        "static",
        "credits",
        "faq",
        "license_text",
    ):
        return None
    origin = request.headers.get("Origin")
    source = request.headers.get("Sec-Fetch-Site")
    if (
        (origin is not None and origin != request.host_url.rstrip("/"))
        or (source is not None and source != "same-origin")
        or (
            request.referrer
            and not request.referrer.startswith(request.host_url)
        )
    ):
        return jsonify(error="Use the local LocaPort page."), 403
    return None


@app.after_request
def browser_policy(response):
    geocoder = f"https://{GEOCODER_HOST} " if GEOCODER_HOST else ""
    response.headers.update(
        {
            "Content-Security-Policy": (
                "default-src 'none'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data: https://tile.openstreetmap.org "
                "https://tiles.stadiamaps.com "
                "https://*.tile.openstreetmap.fr "
                "https://tileserver.memomaps.de "
                "https://server.arcgisonline.com; "
                f"connect-src 'self' {geocoder}"
                "https://routing.openstreetmap.de; "
                "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
            ),
            "X-Frame-Options": "DENY",
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Cache-Control": "no-store",
        }
    )
    return response


def selected_device():
    data = request.get_json()
    serial = data.get("udid") if isinstance(data, dict) else None
    if not isinstance(serial, str) or not re.fullmatch(
        r"[a-zA-Z0-9_-]{1,128}", serial
    ):
        raise BadRequest("Select a device and try again.")
    return serial, data.get("connType")


def get_user_country():
    language = locale.getlocale()[0] or ""
    return pycountry.countries.get(alpha_2=language.split("_")[-1].upper())


@app.get("/api/fuel/prices")
def fuel_prices():
    return jsonify(fuel.world.get())


@app.get("/api/fuel/stations")
def fuel_stations():
    return jsonify(fuel.stations.get())


@app.get("/api/fuel/rates")
def fuel_rates():
    return jsonify(fuel_money.exchange.get())


@app.get("/api/fuel/markets")
def station_markets():
    return jsonify(stations.catalog() | {"currencies": fuel_money.CURRENCIES})


@app.get("/api/fuel/clubs/<country>")
def club_stations(country):
    if country not in stations.CLUB_COUNTRIES:
        raise BadRequest("Unknown market.")
    return jsonify(stations.clubs.get().get(country, []))


@app.get("/api/fuel/australia")
def australian_stations():
    return jsonify(stations.australian_reports(fuel.stations.get()))


def station_radius(data):
    radius = data.get("radiusKm", stations.RADIUS_KM)
    if type(radius) not in (int, float) or not (
        0 < radius <= stations.MAX_RADIUS_KM
    ):
        raise BadRequest("Choose a valid search radius.")
    return radius


def valid_market(code):
    return (
        isinstance(code, str)
        and re.fullmatch("[A-Z]{2}", code) is not None
        and pycountry.countries.get(alpha_2=code) is not None
    )


@app.post("/api/fuel/us")
@app.post("/api/fuel/search")
def search_station_prices():
    data = request.get_json()
    lat, lng = coordinates(data)
    country = "US" if request.path == "/api/fuel/us" else data.get("country")
    grade = data.get("grade")
    border_mode = data.get("borderMode", "auto")
    if border_mode not in ("auto", "include", "exclude"):
        raise BadRequest("Choose a valid cross-border setting.")
    if (
        not valid_market(country)
        or not isinstance(grade, str)
        or grade not in stations.grades_for(country)
    ):
        raise BadRequest("Choose a country and fuel grade.")
    try:
        result = station_search.search(
            country,
            grade,
            lat,
            lng,
            data.get("city"),
            data.get("state"),
            station_radius(data),
            border_mode,
        )
        # Comparisons and display overrides use the very same quote.
        if data.get("includeRates") is True and result.get("fx") is None:
            result["fx"] = fuel_money.exchange.get()
        return jsonify(result)
    except (TypeError, ValueError):
        raise BadRequest("Choose a valid city and region.") from None


@app.post("/api/fuel/nearby")
def nearby_stations():
    data = request.get_json()
    lat, lng = coordinates(data)
    country, grade = data.get("country"), data.get("grade")
    if (
        not valid_market(country)
        or not isinstance(grade, str)
        or grade not in stations.LIQUIDS
    ):
        raise BadRequest("Choose a country and fuel grade.")
    try:
        return jsonify(
            stations.nearby(country, grade, lat, lng, station_radius(data))
        )
    except (requests.RequestException, *stations.BAD_ROW):
        return jsonify(error="Station search unavailable. Try again."), 502


@app.post("/api/fuel/import")
def import_stations():
    # This one local-only, read-only operation accepts larger bodies.
    if request.mimetype != "text/csv":
        raise BadRequest("Choose a CSV file.")
    request.max_content_length = CSV_LIMIT
    try:
        rows = stations.station_csv(request.get_data().decode("utf-8-sig"))
    except (csv.Error, UnicodeError):
        rows = {}
    if not rows:
        return jsonify(error="No valid station records in this CSV."), 400
    return jsonify(
        {
            code: {
                "name": stations.country_name(code),
                "code": code,
                "rows": items,
                "providers": ["file"],
            }
            for code, items in rows.items()
        }
    )


# Keep older clients using the Australian station endpoints working.
def station_prices():
    regions = fuel.stations.get()
    if not regions:
        return None
    region = request.args.get("region", "All")
    return regions.get(region, {}).get("prices", {})


@app.get("/api/data/<fuel_type>")
def get_fuel_type_data(fuel_type):
    prices = station_prices()
    if prices is None:
        return jsonify({}), 503
    return jsonify(prices.get(fuel_type))


@app.get("/api/fuel_types")
def get_fuel_types():
    prices = station_prices()
    if prices is None:
        return jsonify({}), 503
    return jsonify(sorted(prices))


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
    session = request.headers.get(SESSION_HEADER)
    try:
        return devices.call(
            operation,
            *args,
            timeout=timeout,
            session=session,
            check_session=request.environ.get("locaport.check_session", False),
        )
    except (SessionError, DeveloperModeIsNotEnabledError):
        raise
    except (
        PasscodeRequiredError,
        PasswordRequiredError,
        PairingDialogResponsePendingError,
    ):
        raise SessionError(
            "Unlock your iPhone, accept any trust prompt and try again."
        ) from None
    except DeviceHasPasscodeSetError:
        raise SessionError(
            "Your passcode blocks the USB request. Keep your passcode on. "
            "Open LocaPort Help for the steps to follow on your iPhone."
        ) from None
    except Exception as exc:
        # Driver errors can include IDs, pairing paths and service URLs.
        logger.warning(
            "Device operation %s failed (%s)",
            operation.__name__,
            type(exc).__name__,
        )
        raise SessionError(
            "Device unavailable. Unlock the phone, check the connection "
            "and retry."
        ) from None


@app.errorhandler(SessionChanged)
def stale_session(error):
    return jsonify(error=str(error), session_changed=True), 409


@app.errorhandler(SessionError)
def device_error(error):
    return jsonify(error=str(error)), 503


@app.get("/list_devices")
def py_list_devices():
    return jsonify(device_call(devices.discover))


@app.post("/setup_wifi")
def setup_wifi():
    serial, transport = selected_device()
    if transport != "USB":
        raise BadRequest("Select a USB device to set up Wi-Fi.")
    return jsonify(device_call(devices.setup_wifi, serial, timeout=60))


@app.post("/enable_developer_mode")
def enable_developer_mode_route():
    serial, _ = selected_device()
    device_call(devices.enable_developer_mode, serial, timeout=120)
    return jsonify(success=True)


@app.post("/connect_device")
def connect_device():
    global location
    serial, transport = selected_device()
    if transport not in ("USB", "Network", "Bonjour", "Remote", "Manual"):
        raise BadRequest("Select a valid USB or Wi-Fi connection.")
    location = None
    try:
        result = device_call(devices.connect, serial, transport, timeout=120)
        session = result.pop("session", None)
        response = jsonify(result)
        if session:
            response.headers[SESSION_HEADER] = session
        return response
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
    if request.is_json:
        point = coordinates(request.get_json())
    elif request.get_data():
        raise BadRequest("Send the coordinates as JSON.")
    else:
        point = location
    if point is None:
        raise BadRequest(
            "Choose a point on the map or enter coordinates first."
        )
    device_call(devices.simulate, *point)
    return "Location set successfully"


@app.post("/stop_location")
def stop_location():
    global location
    device_call(devices.clear)
    location = None
    return "Location cleared successfully"


@app.post("/stop_tunnel")
def stop_tunnel_thread():
    global location
    device_call(devices.disconnect)
    location = None
    return jsonify("Tunnel stopped")


@app.post("/exit")
def exit_app():
    device_call(devices.disconnect)
    return jsonify(success=True)


@app.get("/license")
def license_text():
    return send_file(ROOT / "LICENSE", mimetype="text/plain")


@app.get("/credits")
def credits():
    return send_file(ROOT / "NOTICE.md", mimetype="text/plain")


@app.get("/faq")
def faq():
    # Render only the bundled guide. Links work in the installed app
    # without loading remote images or accepting embedded HTML.
    md = MarkdownIt("commonmark", {"html": False}).disable("image")
    tokens = md.parse((ROOT / "FAQ.md").read_text(encoding="utf-8"))
    for i, token in enumerate(tokens):
        if token.type == "heading_open":
            title = tokens[i + 1].content.lower()
            slug = re.sub(r"[^a-z0-9 -]", "", title).replace(" ", "-")
            token.attrSet("id", slug)
    guide = md.renderer.render(tokens, md.options, {})
    return render_template("faq.html", guide=guide)


@app.get("/")
def index():
    country = get_user_country()
    return render_template(
        "map.html",
        geocoder_host=GEOCODER_HOST,
        country_code=country.alpha_2 if country else "",
        app_version_num=APP_VERSION_NUMBER,
    )


def bonjour_diagnostic(record):
    # The library appends macOS permission advice even for "no route to
    # host". Keep the actual network error. DeviceSession evaluates access
    # denials separately after checking the USB and Wi-Fi results together.
    if (
        str(record.msg).startswith("bonjour discovery is blocked:")
        and isinstance(record.args, tuple)
        and record.args
    ):
        record.msg = "Bonjour could not send a discovery query (%s)."
        record.args = (record.args[0],)
    return True


async def empty_discovery():
    return {}


def main():
    parser = argparse.ArgumentParser(
        description="LocaPort desktop location simulator"
    )
    parser.add_argument(
        "--smoke-test",
        nargs="?",
        const=APP_VERSION_NUMBER,
        help=argparse.SUPPRESS,
    )
    if sys.platform == "linux" and getattr(sys, "frozen", False):
        parser.add_argument(
            "--install-launcher",
            action="store_true",
            help="Add this copy to your Applications menu and exit",
        )
    parser.add_argument("--wifihost", help="Wi-Fi address of a paired device")
    parser.add_argument(
        "--udid", help="Device identifier for paired Wi-Fi discovery"
    )
    args = parser.parse_args()
    if getattr(args, "install_launcher", False):
        try:
            path = desktop.install_launcher(
                sys.executable, ROOT / "images/LocaPort.png"
            )
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print(f"Installed LocaPort launcher at {path}")
        return
    smoke = args.smoke_test is not None
    if smoke:
        if args.smoke_test != APP_VERSION_NUMBER:
            parser.error("Unexpected packaged version")
        # Check the packaged ISO data without contacting any fuel providers.
        if not (
            pycountry.countries.get(alpha_2="CA")
            and pycountry.subdivisions.get(code="CA-ON")
            and pycountry.currencies.get(alpha_3="CAD")
        ):
            parser.error("Missing country, subdivision or currency data")
        devices.discover = empty_discovery
    devices.host, devices.identifier = args.wifihost, args.udid
    # Access logs and device libraries may log request URLs, local paths,
    # network addresses and pairing identifiers even during discovery.
    logging.basicConfig(level=logging.WARNING)
    logger.setLevel(logging.INFO)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    logging.getLogger("pymobiledevice3").setLevel(logging.CRITICAL)
    logging.getLogger("pymobiledevice3.bonjour").addFilter(bonjour_diagnostic)
    try:
        return desktop.run(app, smoke=smoke)
    finally:
        devices.shutdown()


if __name__ == "__main__":
    sys.exit(main())
