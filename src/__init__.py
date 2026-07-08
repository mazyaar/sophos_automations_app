# Copyright 2026 Maziyar Hamzavi
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os
import csv
import io
import requests
import urllib3
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_escape
import logging
from dotenv import load_dotenv
from flask import Flask, request, redirect, url_for, render_template

# Loads .env when running locally (python app.py). In the container, the
# real values come from `docker run --env-file .env`, so this is a no-op
# there (env vars are already set) — but it makes local/dev runs work too
# without needing a separate mechanism.
load_dotenv()

# app.py lives in /src/app/, but templates/static live at /src/templates
# and /src/static (nginx also serves /static/ directly from there) — so
# these paths must be set explicitly rather than relying on Flask's
# default "relative to this file" resolution.
app = Flask(__name__, template_folder="templates", static_folder="static")

LOG_DIR = "/logs"
if not os.path.exists(LOG_DIR):
    os.makedirs(LOG_DIR)

logging.basicConfig(
    filename=os.path.join(LOG_DIR, "app.log"),
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

# verify=False is required for XGS's self-signed management cert, which
# otherwise floods logs with InsecureRequestWarning on every API call.
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Firewall configuration — all sourced from environment (.env locally,
# --env-file in Docker). No credentials are hardcoded or defaulted to a
# working value on purpose: if these aren't set, fail loudly rather than
# silently trying "defaultpass" against a real firewall.
SOPHOS_FIREWALL_IP = os.environ.get("SOPHOS_IP")
SOPHOS_API_PORT = os.environ.get("SOPHOS_PORT", "4444")
SOPHOS_USERNAME = os.environ.get("SOPHOS_USER")
SOPHOS_PASSWORD = os.environ.get("SOPHOS_PASS")

if not all([SOPHOS_FIREWALL_IP, SOPHOS_USERNAME, SOPHOS_PASSWORD]):
    logging.warning(
        "SOPHOS_IP / SOPHOS_USER / SOPHOS_PASS not fully set in environment — API calls will fail."
    )

SOPHOS_URL = f"https://{SOPHOS_FIREWALL_IP}:{SOPHOS_API_PORT}/webconsole/APIController"


@app.route("/", methods=["GET"])
def index():
    status_msg = request.args.get("msg", "")
    error_msg = request.args.get("error", "")
    return render_template("index.html", msg=status_msg, error=error_msg, step="upload")


@app.route("/upload", methods=["POST"])
def upload_file():
    object_name = request.form.get("name", "").strip()
    new_desc = request.form.get("description", "").strip()

    if not object_name:
        return redirect(url_for("index", error="Object name is required."))

    try:
        file = request.files["file"]
        stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
        new_ips = [ip.strip() for row in csv.reader(stream) for ip in row if ip.strip()]
    except Exception as e:
        logging.error(f"Failed to read uploaded CSV file: {e}")
        return redirect(
            url_for(
                "index",
                error="Failed to process the uploaded file. Ensure it is a valid CSV format.",
            )
        )

    # object_name is user-controlled -> must be XML-escaped before being
    # embedded in the request body, or a crafted value like
    # `</Filter></Get>` injects arbitrary XML into the Sophos API call.
    safe_object_name = xml_escape(object_name)
    get_xml = f"""<Request APIVersion="2100.1">
        <Login><Username>{xml_escape(SOPHOS_USERNAME or "")}</Username><Password>{xml_escape(SOPHOS_PASSWORD or "")}</Password></Login>
        <Get><IPHost><Filter><key name="Name" criteria="=">{safe_object_name}</key></Filter></IPHost></Get>
    </Request>"""

    existing_ips = []
    existing_desc = ""
    object_exists = False

    try:
        res = requests.post(
            SOPHOS_URL, data={"reqxml": get_xml}, verify=False, timeout=10
        )
        logging.info(f"Sophos GET response for '{object_name}': {res.text[:500]}")
        root = ET.fromstring(res.text)

        name_node = root.find(".//Name")
        if name_node is not None and name_node.text == object_name:
            object_exists = True

            for ip_tag in root.findall(".//IPAddress"):
                if ip_tag.text:
                    existing_ips.append(ip_tag.text.strip())

            list_node = root.find(".//ListOfIPAddresses")
            if list_node is not None and list_node.text:
                existing_ips.extend(
                    [
                        i.strip()
                        for i in list_node.text.replace("\n", ",").split(",")
                        if i.strip()
                    ]
                )

            desc_node = root.find(".//Description")
            if desc_node is not None and desc_node.text:
                existing_desc = desc_node.text.strip()

        existing_ips = list(set(existing_ips))

    except requests.exceptions.RequestException as e:
        logging.error(f"Network error connecting to Sophos: {e}")
        return redirect(
            url_for(
                "index",
                error="Could not connect to the firewall. Please verify the firewall IP and network connection.",
            )
        )
    except ET.ParseError as e:
        logging.error(f"XML Parsing error from Sophos response: {e}")
        return redirect(
            url_for(
                "index",
                error="Received an invalid response from the firewall. Please try again.",
            )
        )
    except Exception as e:
        logging.error(f"Unexpected error during data fetch: {e}")
        return redirect(
            url_for(
                "index",
                error="An unexpected system error occurred while fetching object data.",
            )
        )

    return render_template(
        "index.html",
        step="confirm",
        object_name=object_name,
        new_ips=",".join(new_ips),
        existing_ips=",".join(existing_ips),
        existing_ips_count=len(existing_ips),
        existing_desc=existing_desc,
        new_desc=new_desc,
        object_exists=object_exists,
    )


@app.route("/finalize", methods=["POST"])
def finalize():
    object_name = request.form.get("name", "").strip()
    new_ips_str = request.form.get("new_ips", "")
    existing_ips_str = request.form.get("existing_ips", "")
    existing_desc = request.form.get("existing_desc", "")
    new_desc = request.form.get("new_desc", "")
    object_exists = request.form.get("object_exists", "False") == "True"

    if not object_name:
        return redirect(url_for("index", error="Object name is required."))

    new_ips = new_ips_str.split(",") if new_ips_str else []
    existing_ips = existing_ips_str.split(",") if existing_ips_str else []

    all_ips = list(set([ip for ip in (existing_ips + new_ips) if ip]))
    final_ips_str = ",".join(all_ips)

    final_desc = existing_desc
    if new_desc:
        final_desc = f"{final_desc} | {new_desc}" if final_desc else new_desc

    # Sophos rejects operation="update" against a name that doesn't exist
    # yet, so this switches to "add" for first-time objects. IPFamily is
    # required by the XGS schema for IPHost — omitting it causes rejection
    # on some firmware even though the payload otherwise looks valid.
    operation = "update" if object_exists else "add"
    update_xml = f"""<Request APIVersion="2100.1">
        <Login><Username>{xml_escape(SOPHOS_USERNAME or "")}</Username><Password>{xml_escape(SOPHOS_PASSWORD or "")}</Password></Login>
        <Set operation="{operation}">
            <IPHost>
                <Name>{xml_escape(object_name)}</Name>
                <IPFamily>IPv4</IPFamily>
                <HostType>IPList</HostType>
                <ListOfIPAddresses>{xml_escape(final_ips_str)}</ListOfIPAddresses>
                <Description>{xml_escape(final_desc)}</Description>
            </IPHost>
        </Set>
    </Request>"""
    logging.info(
        f"Sophos {operation.upper()} request for '{object_name}' ({len(all_ips)} IPs)"
    )

    try:
        response = requests.post(
            SOPHOS_URL, data={"reqxml": update_xml}, verify=False, timeout=10
        )

        if '<Status code="200">' in response.text:
            logging.info(
                f"SUCCESS: Object '{object_name}' {operation}d. Total IPs: {len(all_ips)}"
            )
            return render_template(
                "index.html",
                step="result",
                object_name=object_name,
                all_ips=all_ips,
                final_desc=final_desc,
                msg=f"Success! The object '{object_name}' has been {operation}d.",
            )
        else:
            logging.error(
                f"Sophos rejected the {operation} payload. Full response: {response.text}"
            )
            return redirect(
                url_for(
                    "index",
                    error="The firewall rejected the changes. Check /logs/app.log for the exact reason Sophos returned.",
                )
            )

    except requests.exceptions.RequestException as e:
        logging.error(f"Network error during object update: {e}")
        return redirect(
            url_for(
                "index",
                error="A network error occurred while attempting to save changes to the firewall.",
            )
        )
    except Exception as e:
        logging.error(f"Unexpected error during object update: {e}")
        return redirect(
            url_for(
                "index",
                error="An unexpected system error occurred during the update process.",
            )
        )
