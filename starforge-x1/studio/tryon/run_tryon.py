#!/usr/bin/env python3
"""run_tryon.py - try STARFORGE X1 on an avatar in Roblox Studio, nothing uploaded.

Talks to Roblox Studio's built-in MCP server (the StudioMCP program that ships
with Studio) over stdio, so Studio must be open with a place loaded and its
MCP server enabled. Python standard library only.

  python3 run_tryon.py --load-avatar USER_ID --measure my_leg.json   # load + measure, then stop
  python3 run_tryon.py --rig STARFORGE_TryOn.MyAvatar --capture shots/  # try the shoe on

Measuring writes the file scripts/measured_body.py reads (see README,
"Re-target to your avatar"); rebuild with build_all.py, then try it on.

Steps: (optional) load the avatar into workspace.STARFORGE_TryOn.MyAvatar next
to whatever is already in the place; remove its LeftShoe/RightShoe accessories
(on that copy only - the Roblox account is not touched); send the mesh and
texture payload; run build_tryon.luau; (optional) save screenshots.
"""
import argparse
import base64
import json
import os
import queue
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO_MCP = {
    "darwin": "/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP",
}

LOAD_AVATAR = r'''
local Players = game:GetService("Players")
local uid = %d
local maxX = 0
for _, c in ipairs(workspace:GetChildren()) do
	if c.Name ~= "STARFORGE_TryOn" and (c:IsA("Model") or c:IsA("Accessory")) then
		local ok, cf, size = pcall(function() return c:GetBoundingBox() end)
		if ok and cf then maxX = math.max(maxX, cf.Position.X + size.X / 2) end
	end
end
local old = workspace:FindFirstChild("STARFORGE_TryOn")
if old then old:Destroy() end
local holder = Instance.new("Model")
holder.Name = "STARFORGE_TryOn"
local ok, rig = pcall(function() return Players:CreateHumanoidModelFromUserIdAsync(uid) end)
if not ok then ok, rig = pcall(function() return Players:CreateHumanoidModelFromUserId(uid) end) end
assert(ok, "could not load avatar: " .. tostring(rig))
rig.Name = "MyAvatar"
rig.Parent = holder
holder.Parent = workspace
for _, p in ipairs(rig:GetDescendants()) do if p:IsA("BasePart") then p.Anchored = true end end
rig:PivotTo(CFrame.new(maxX + 12, rig:GetPivot().Position.Y, 0))
return "loaded avatar into workspace.STARFORGE_TryOn.MyAvatar"
'''

FIND_SHOES = r'''
local rig = workspace
for name in string.gmatch("%s", "[^%%.]+") do rig = rig[name] end
local out = {}
for _, n in ipairs({"STARFORGE_LeftShoe", "STARFORGE_RightShoe"}) do
	local p = rig:FindFirstChild(n)
	if p then table.insert(out, {name = n, pos = {p.Position.X, p.Position.Y, p.Position.Z}}) end
end
return game:GetService("HttpService"):JSONEncode(out)
'''


class StudioMCP:
    def __init__(self, binary):
        self.proc = subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, bufsize=0)
        self.q = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.next_id = 1
        self._request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                     "clientInfo": {"name": "starforge-tryon", "version": "1.0"}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _read(self):
        for line in self.proc.stdout:
            self.q.put(line)
        self.q.put(None)

    def _send(self, obj):
        self.proc.stdin.write((json.dumps(obj) + "\n").encode())
        self.proc.stdin.flush()

    def _request(self, method, params, timeout=300):
        rid = self.next_id
        self.next_id += 1
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        while True:
            line = self.q.get(timeout=timeout)
            if line is None:
                raise RuntimeError("StudioMCP exited")
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("id") == rid:
                if "error" in msg:
                    raise RuntimeError(json.dumps(msg["error"]))
                return msg["result"]

    def tool(self, name, args, timeout=300):
        res = self._request("tools/call", {"name": name, "arguments": args}, timeout)
        texts, images = [], []
        for c in res.get("content", []):
            if c.get("type") == "text":
                texts.append(c["text"])
            elif c.get("type") == "image":
                images.append(base64.b64decode(c["data"]))
        if res.get("isError"):
            raise RuntimeError("%s failed: %s" % (name, "\n".join(texts)))
        return "\n".join(texts), images

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.terminate()
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--studio-mcp", default=STUDIO_MCP.get(sys.platform), help="path to Studio's StudioMCP program")
    ap.add_argument("--studio-id", help="Studio instance id (default: the only one open)")
    ap.add_argument("--load-avatar", type=int, metavar="USER_ID", help="load this user's current avatar first")
    ap.add_argument("--rig", default="STARFORGE_TryOn.MyAvatar", help="rig path under workspace")
    ap.add_argument("--sides", default="auto", choices=["auto", "left", "right", "both"])
    ap.add_argument("--keep-old-shoes", action="store_true")
    ap.add_argument("--snap-to-ground", action="store_true")
    ap.add_argument("--data", default=HERE, help="folder with STARFORGE_LEFT_mesh.json and *.b64")
    ap.add_argument("--capture", metavar="DIR", help="save screenshots of the result here")
    ap.add_argument("--measure", metavar="OUT_JSON", help="measure the rig's LeftFoot + LeftLowerLeg, save, and stop")
    a = ap.parse_args()
    if not a.studio_mcp or not os.path.exists(a.studio_mcp):
        sys.exit("StudioMCP not found; pass --studio-mcp")

    mcp = StudioMCP(a.studio_mcp)
    try:
        sid = a.studio_id
        if not sid:
            studios = json.loads(mcp.tool("list_roblox_studios", {})[0])["studios"]
            if len(studios) != 1:
                sys.exit("open studios: %s - pass --studio-id" % [(s["id"], s["name"]) for s in studios])
            sid = studios[0]["id"]
            print("studio:", studios[0]["name"], sid)

        def luau(code, timeout=300):
            return mcp.tool("execute_luau", {"studio_id": sid, "datamodel_type": "Edit", "code": code}, timeout)[0]

        if a.load_avatar:
            print(luau(LOAD_AVATAR % a.load_avatar))
        cfg = {"rigPath": a.rig, "sides": a.sides, "removeOldShoes": not a.keep_old_shoes,
               "snapToGround": a.snap_to_ground}
        luau("shared.STARFORGE_TRYON_CONFIG = game:GetService('HttpService'):JSONDecode([==[%s]==])\nreturn 'ok'"
             % json.dumps(cfg))
        if a.measure:
            with open(os.path.join(HERE, "measure_left_leg.luau")) as fh:
                result = luau(fh.read())
            data = json.loads(result)
            with open(a.measure, "w") as fh:
                json.dump(data, fh, indent=1)
            print("measured %d sections -> %s" % (len(data["sections"]), a.measure))
            return
        with open(os.path.join(a.data, "STARFORGE_LEFT_mesh.json")) as fh:
            mesh_json = fh.read()
        parts = ['shared.STARFORGE_TRYON_PAYLOAD = {mesh = game:GetService("HttpService"):JSONDecode([==[%s]==])' % mesh_json]
        for key in ("color", "normal", "metal", "rough"):
            with open(os.path.join(a.data, "STARFORGE_LEFT_%s.b64" % key)) as fh:
                parts.append('%s = "%s"' % (key, fh.read().strip()))
        t = time.time()
        luau(",\n".join(parts) + "}\nreturn 'payload ok'")
        print("payload sent in %.1f s" % (time.time() - t))
        with open(os.path.join(HERE, "build_tryon.luau")) as fh:
            print(luau(fh.read()))

        if a.capture:
            os.makedirs(a.capture, exist_ok=True)
            shoes = json.loads(luau(FIND_SHOES % a.rig))
            for shoe in shoes:
                x, y, z = shoe["pos"]
                views = {"front": (x - 0.6, y + 0.9, z - 3.2), "side": (x - 3.2, y + 0.7, z - 0.4),
                         "back": (x + 1.2, y + 1.0, z + 3.0), "full": (x - 1.0, y + 2.6, z - 7.5)}
                for name, cam in views.items():
                    look = (x, y + (1.6 if name == "full" else 0.15), z)
                    _t, imgs = mcp.tool("screen_capture", {"studio_id": sid, "capture_id": "%s_%s" % (shoe["name"], name),
                                                           "camera_position": list(cam), "look_at_position": list(look)})
                    for k, data in enumerate(imgs):
                        p = os.path.join(a.capture, "%s_%s.jpg" % (shoe["name"], name))
                        with open(p, "wb") as fh:
                            fh.write(data)
                        print("saved", p)
    finally:
        mcp.close()


if __name__ == "__main__":
    main()
