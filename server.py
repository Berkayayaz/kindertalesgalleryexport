from http.server import BaseHTTPRequestHandler, HTTPServer
import urllib.request
import json
import ssl
import os

# Ignore SSL certificate errors
ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

class DownloadHandler(BaseHTTPRequestHandler):
    # Allow the browser to talk to this local server (Bypasses CORS)
    def do_OPTIONS(self):
        self.send_response(200, "ok")
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header("Access-Control-Allow-Headers", "X-Requested-With, Content-type")
        self.end_headers()

    def do_POST(self):
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length)
        data = json.loads(post_data.decode('utf-8'))

        url = data.get('url')
        filename = data.get('filename')

        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, context=ctx) as response, open(filename, 'wb') as out_file:
                out_file.write(response.read())
            
            self.send_response(200)
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(b'{"status": "success"}')
            print(f"Successfully downloaded: {filename}")
        except Exception as e:
            print(f"Error downloading {filename}: {e}")
            self.send_response(500)
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(b'{"status": "error"}')

    # Suppress the default HTTP logging to keep the console clean
    def log_message(self, format, *args):
        pass

server_address = ('', 8000)
httpd = HTTPServer(server_address, DownloadHandler)
print("Listening for images from the browser... Leave this window open!")
print(f"Files will be saved to: {os.getcwd()}")
httpd.serve_forever()