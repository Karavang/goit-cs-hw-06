# main.py (with fixes)
from http.server import HTTPServer, BaseHTTPRequestHandler
import pathlib
import urllib
import socket
import json
from pymongo import MongoClient
from dotenv import load_dotenv
import os
from threading import Thread
import signal
import sys
import mimetypes

load_dotenv()
mongo = MongoClient(os.getenv("MONGO"))
db = mongo.book


def udp_server(host="0.0.0.0", port=5555):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((host, port))
            print(f"[UDP] Listening on {host}:{port}")
            while True:
                data, addr = s.recvfrom(4096)
                try:
                    decoded = json.loads(data.decode())
                    if (
                        isinstance(decoded, dict)
                        and "name" in decoded
                        and "message" in decoded
                    ):
                        db.message.insert_one(
                            {"name": decoded["name"], "message": decoded["message"]}
                        )
                        print(f"[MongoDB] Inserted from {addr}: {decoded}")
                        s.sendto(b"OK", addr)
                    else:
                        s.sendto(b"ERROR: Invalid format", addr)
                except json.JSONDecodeError:
                    s.sendto(b"ERROR: Invalid JSON", addr)
                except Exception as e:
                    print(f"[UDP Error] {e}")
                    s.sendto(f"ERROR: {str(e)}".encode(), addr)
    except Exception as e:
        print(f"[UDP Server Error] {e}")
        sys.exit(1)


class HTTPRequestHandler(BaseHTTPRequestHandler):

    def do_GET(self):
        try:
            pr_url = urllib.parse.urlparse(self.path)
            if pr_url.path == "/":
                self.send_html_file("index.html")
            elif pr_url.path == "/message":
                self.send_html_file("message.html")
            elif self.path == "/getData":

                data = list(db.message.find())
                for item in data:
                    item["_id"] = str(item["_id"])
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(data).encode())
            else:
                if pathlib.Path().joinpath(pr_url.path[1:]).exists():
                    self.send_static()
                else:
                    self.send_html_file("error.html", 404)

        except Exception as e:
            print(f"[GET Error] {e}")
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(
                json.dumps({"status": "error", "message": str(e)}).encode()
            )

    def do_POST(self):
        if self.path == "/message":
            try:
                # Check for Content-Length header
                if "Content-Length" not in self.headers:
                    self.send_response(411)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(
                        json.dumps(
                            {
                                "status": "error",
                                "message": "Content-Length header required",
                            }
                        ).encode()
                    )
                    return

                length = int(self.headers["Content-Length"])
                body = self.rfile.read(length)

                # Get content type and parse accordingly
                content_type = self.headers.get("Content-Type", "")

                # Handle JSON content type
                if "application/json" in content_type:
                    try:
                        json_data = json.loads(body.decode())
                        username = json_data.get("username", "").strip()
                        message = json_data.get("message", "").strip()
                    except json.JSONDecodeError:
                        self.send_response(400)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        self.wfile.write(
                            json.dumps(
                                {
                                    "status": "error",
                                    "message": "Invalid JSON format",
                                }
                            ).encode()
                        )
                        return
                # Handle form data (fallback for compatibility)
                else:
                    data_parse = urllib.parse.unquote_plus(body.decode())
                    form_data = {}
                    for el in data_parse.split("&"):
                        if "=" in el:
                            k, v = el.split("=", 1)
                            form_data[k] = v
                    username = form_data.get("username", "").strip()
                    message = form_data.get("message", "").strip()

                # Validate required fields
                if not username or not message:
                    self.send_response(400)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(
                        json.dumps(
                            {
                                "status": "error",
                                "message": "Username and message are required",
                            }
                        ).encode()
                    )
                    return

                # Prepare UDP payload
                udp_payload = {
                    "name": username,
                    "message": message,
                }

                # Send to UDP server
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp_sock:
                    udp_sock.settimeout(2)
                    udp_sock.sendto(
                        json.dumps(udp_payload).encode(), ("localhost", 5555)
                    )
                    try:
                        resp, _ = udp_sock.recvfrom(4096)
                        if resp.decode() == "OK":
                            self.send_response(201)
                            self.send_header("Content-Type", "application/json")
                            self.end_headers()
                            self.wfile.write(json.dumps({"status": "success"}).encode())
                        else:
                            self.send_response(400)
                            self.send_header("Content-Type", "application/json")
                            self.end_headers()
                            self.wfile.write(
                                json.dumps(
                                    {"status": "error", "message": resp.decode()}
                                ).encode()
                            )
                    except socket.timeout:
                        self.send_response(504)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        self.wfile.write(
                            json.dumps(
                                {
                                    "status": "error",
                                    "message": "No ACK from UDP server",
                                }
                            ).encode()
                        )
            except Exception as e:
                print(f"[POST Error] {e}")
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(
                    json.dumps(
                        {
                            "status": "error",
                            "message": str(e),
                        }
                    ).encode()
                )
        else:
            self.send_response(404)
            self.end_headers()

    def send_html_file(self, filename, status=200):
        self.send_response(status)
        self.send_header("Content-type", "text/html")
        self.end_headers()
        with open(filename, "rb") as fd:
            self.wfile.write(fd.read())

    def send_static(self):
        try:
            self.send_response(200)
            mime_type, _ = mimetypes.guess_type(self.path)
            if mime_type:
                self.send_header("Content-type", mime_type)
            else:
                self.send_header("Content-type", "application/octet-stream")
            self.end_headers()

            with open(f".{self.path}", "rb") as file:
                self.wfile.write(file.read())

        except FileNotFoundError:
            self.send_response(404)
            self.send_header("Content-type", "text/html")
            self.end_headers()
            self.wfile.write(b"<h1>404 - File Not Found</h1>")


def signal_handler(sig, frame):
    print("\nShutting down servers...")
    httpd.shutdown()
    mongo.close()
    print("Servers stopped.")
    sys.exit(0)


if __name__ == "__main__":

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        udp_thread = Thread(target=udp_server, daemon=True)
        udp_thread.start()
        httpd = HTTPServer(("0.0.0.0", 8001), HTTPRequestHandler)
        print("[HTTP] Listening on 0.0.0.0:8001")
        httpd.serve_forever()
    except Exception as e:
        print(f"[Main Error] {e}")
        sys.exit(1)
