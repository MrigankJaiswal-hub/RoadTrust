# RoadTrust public viewer
Run on the laptop. Requires the existing SSH forward from laptop 8101 to UNO Q 8101.

1. `python3 -m unittest -v test_viewer`
2. `python3 viewer.py` (keep open)
3. Open http://127.0.0.1:8103 and verify live readings.
4. In another laptop terminal run `cloudflared tunnel --url http://127.0.0.1:8103`.
5. Share the printed HTTPS trycloudflare.com URL. Stop the tunnel with Ctrl+C.

Only root HTML and exact GET /api/state are exposed. State is filtered to explicit display fields; no event bodies, endpoint addresses or device paths. POST/PUT/PATCH/DELETE fail with 405, all other GET routes fail with 404. No arbitrary upstream URLs are accepted. The full dashboard remains on private port 8101. Public data is viewable by anyone holding the URL. This is a temporary demonstration, not production hosting. No domain or account is required for a Quick Tunnel. The hostname changes on restart. Viewer uses the laptop's existing SSH tunnel and therefore does not require copying EC2 keys to UNO Q.

Tested: route blocking, field filtering, upstream failure handling. Live public connectivity must be verified after deployment. No public URL has yet been created by this package.
