"""无窗口三维动作预演。米制坐标，Y 向上，摄影机默认在 +Z 一侧。"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

from story import fields, load_plan, require

try:
    import numpy as np
    from numba import njit
except ImportError as exc:
    raise SystemExit(f"三维预演需要 NumPy、Numba 和 FFmpeg。{exc}")


def vec(*xyz):
    return np.array(xyz, dtype=float)


def unit(a):
    length = np.linalg.norm(a)
    require(length > 1e-7, "零长度方向，请检查相机、肢体或目标位置")
    return a / length


UP = vec(0, 1, 0)
SUN = unit(vec(-0.50, 0.83, 0.48))
DARK = vec(34, 48, 66)
WHITE = vec(245, 241, 213)
FPS = 24
W, H = 1600, 900  # 输出前缩至 1280×720，减轻轮廓锯齿。


def color(s):
    require(isinstance(s, str) and len(s) == 7 and s[0] == "#", "颜色请写成 #RRGGBB")
    return vec(*(int(s[i:i+2], 16) for i in (1, 3, 5)))


@njit
def raster(frame, depth, triangles, rgb):
    """屏幕空间三角形，按倒深度测试遮挡并插值颜色。"""
    H, W = depth.shape
    for k in range(len(triangles)):
        a, b, c = triangles[k, 0], triangles[k, 1], triangles[k, 2]
        ax, ay, az = a
        bx, by, bz = b
        cx, cy, cz = c
        lo_x = max(0, math.ceil(min(ax, bx, cx)))
        hi_x = min(W-1, math.floor(max(ax, bx, cx)))
        lo_y = max(0, math.ceil(min(ay, by, cy)))
        hi_y = min(H-1, math.floor(max(ay, by, cy)))
        det = (bx-ax)*(cy-ay)-(by-ay)*(cx-ax)
        if abs(det) < 1e-6 or hi_x < lo_x or hi_y < lo_y:
            continue
        dx_b, dx_c = (cy-ay) / det, (ay-by) / det
        dy_b, dy_c = (ax-cx) / det, (bx-ax) / det
        for y in range(lo_y, hi_y+1):
            b0 = (y-ay)*dy_b - ax*dx_b
            c0 = (y-ay)*dy_c - ax*dx_c
            for x in range(lo_x, hi_x+1):
                v, w = b0 + x*dx_b, c0 + x*dx_c
                u = 1.0-v-w
                if min(u,v,w) < -1e-6:
                    continue
                z = u*az + v*bz + w*cz
                if z > depth[y, x]:
                    depth[y, x] = z
                    for i in range(3):
                        frame[y,x,i] = u*rgb[k,0,i] + v*rgb[k,1,i] + w*rgb[k,2,i]


def ball_mesh():
    lat, lon = np.mgrid[-math.pi/2:math.pi/2:11j, 0:math.tau:17j]
    pts = np.stack([np.cos(lat)*np.cos(lon), np.sin(lat), np.cos(lat)*np.sin(lon)], 2)
    p = np.stack((pts[:-1,:-1], pts[1:,:-1], pts[1:,1:], pts[:-1,1:]), 2)
    return p.reshape(-1,4,3)[:, [0,1,2,0,2,3]].reshape(-1,3)


BALL = ball_mesh()


def box(at, size, shade):
    centers = []
    colors = []
    for i in range(3):
        for sign in (1, -1):
            local = np.array([[sign, -1,-1],[sign,1,-1],[sign,1,1],[sign,-1,1]])
            centers.extend(np.roll(local, i, 1)[[0,1,2,0,2,3]] * np.array(size)/2 + at)
            colors.extend([shade * (0.77 + 0.28 * SUN[i] * sign)] * 6)
    return np.array(centers), np.array(colors)


class Scene:
    def __init__(self, blocks, size=(W,H)):
        self.size = size
        width, H = size
        self.static = [box(at, size, color(s)) for at, size, s in blocks]
        self.parts = []
        t = np.linspace(0, 1, H).reshape(-1,1,1) ** 0.7
        self.sky = np.uint8((1-t)*vec(119,169,193)+t*vec(253,232,190))

    def shape(self, origin, axes, radii, shade):
        pos = (BALL*radii) @ axes.T + origin
        ns = (BALL/radii) @ axes.T
        intensity = (ns @ SUN) / np.linalg.norm(ns, axis=1)
        lit = (0.76+0.26*intensity[:,None]) * shade
        self.parts.append((pos, lit))

    def bone(self, start, end, r, shade):
        axis = unit(end-start)
        side = unit(np.cross(axis, UP if abs(axis[1]) < .97 else vec(1,0,0)))
        axes = np.column_stack((side, axis, np.cross(side, axis)))
        self.shape((start+end)/2, axes, (r, np.linalg.norm(end-start)/2+r*.62, r), shade)

    def draw(self, eye, aim, lens):
        forward = unit(aim-eye)
        right = unit(np.cross(forward, UP))
        view = np.column_stack((right, np.cross(right, forward), forward))
        points, shades = zip(*(self.static+self.parts))
        self.parts.clear()
        pos = (np.concatenate(points) - eye) @ view
        rgb = np.concatenate(shades)
        # 截取近裁剪面，避免摄影机穿过前景时整块地板突然消失。
        pos, rgb = near_clip(pos, rgb)
        fog = np.minimum(.85, np.maximum(0, (pos[:,2:3]-7)*.032))
        rgb = np.clip(rgb*(1-fog)+vec(193,209,211)*fog, 0, 255)
        inv = 1/pos[:,2]
        W, H = self.size
        scale = W*lens/36.0
        screen = np.column_stack((W/2+pos[:,0]*scale*inv, H/2-pos[:,1]*scale*inv, inv))
        frame = np.empty((H,W,3), np.uint8)
        frame[:] = self.sky
        raster(frame, np.zeros((H,W), np.float32), screen.reshape(-1,3,3), rgb.reshape(-1,3,3))
        return frame


def near_clip(pos, rgb):
    near = 0.06
    if pos[:,2].min() >= near:
        return pos, rgb
    tris = np.hstack((pos, rgb)).reshape(-1,3,6)
    count = (tris[:,:,2] >= near).sum(axis=1)
    result = [tris[count==3].reshape(-1,6)]
    for tri in tris[(count>0) & (count<3)]:
        poly = []
        for a, b in zip(tri, (tri[1],tri[2],tri[0])):
            if a[2] >= near:
                poly.append(a)
            if (a[2] >= near) != (b[2] >= near):
                poly.append(a+(b-a)*((near-a[2])/(b[2]-a[2])))
        result.append(np.array(poly)[[0,1,2] if len(poly)==3 else [0,1,2,0,2,3]])
    vertices = np.vstack(result)
    return vertices[:,:3], vertices[:,3:]


def bend(a, b, length, pole):
    """等长两段骨的关节位置。"""
    axis = unit(b-a)
    outward = unit(pole - np.dot(axis,pole)*axis)
    return (a+b)*.5 + math.sqrt(max(0, length**2 - np.dot(b-a,b-a)*.25))*outward


POSES = {"neutral", "speak", "stand", "run", "load", "air", "land", "guard", "strike", "dodge"}


def pose(name, phase, side):
    """骨盆高度、躯干前倾、脚踝相对地面和手腕相对肩部的局部坐标。"""
    p = (phase + (.5 if side<0 else 0)) % 1
    if name == "run":
        u = max(0, (p-.32)/.68)
        foot = (.16-p)*2.65 if p<.32 else -.424*math.cos(math.pi*u)-.16*math.sin(2*math.pi*u)
        lift = .42*math.sin(math.pi*u)
        arm = math.cos(math.tau*(p+.10))
        return vec(.875-.04*math.sin(4*math.pi*p), .19, foot, .094+lift,
                   .14-.42*arm, -.28-.26*arm)
    return vec(*{
        "neutral": (1.03, .015, .076*side, .094, .055, -.625),
        "speak": (1.025, .074, .076*side, .094, .40 if side>0 else .08, -.24 if side>0 else -.62),
        "stand": (.91, .02, .21*side, .094, .05, -.59),
        "load":  (.63, .28, .32*side, .094, -.43, -.34),
        "air":   (.88, .14, .46*side, .30+.12*side, .06-.49*side, .03-.23*side),
        "land":  (.61, .26, .31*side, .094, .38, -.30+.22*side),
        "guard": (.80, .12, .31*side, .094, .35+.09*side, .04+.12*side),
        "strike":(.78, .24, .4*side, .094, .42+.20*side, -.04-.04*side),
        "dodge": (.57, .22, .35*side, .094, .31, .08-.06*side),
    }[name])


def pair(keys, t):
    i = next((j for j in range(1, len(keys)) if t <= keys[j][0]), len(keys)-1)
    a, b = keys[i-1], keys[i]
    return i, (t-a[0])/(b[0]-a[0])


def camera(keys, t):
    # 相邻关键点切线共用，跟拍经过中间点时保持速度连续。
    i, u = pair(keys, t)
    def values(k):
        return vec(*k[1], *k[2], k[3])
    def tangent(j):
        a, b = keys[max(0,j-1)], keys[min(j+1,len(keys)-1)]
        return (values(b)-values(a))/(b[0]-a[0])
    dt = keys[i][0]-keys[i-1][0]
    v = (values(keys[i-1])*(1-u)**2*(1+2*u) + values(keys[i])*u*u*(3-2*u)
         + dt*u*(1-u)*((1-u)*tangent(i-1)-u*tangent(i)))
    require(v[6] > 0, "焦距插值无效")
    return v[:3], v[3:6], v[6]


def movement(actor, t):
    keys = actor["keys"]
    i, u = pair(keys, t)
    a, b = keys[i-1], keys[i]
    origin = vec(*a[1])*(1-u) + vec(*b[1])*u
    floor = origin.copy()
    for takeoff, landing in actor.get("jumps", []):
        if takeoff < t < landing:
            origin[1] += 4.905*(t-takeoff)*(landing-t)
    yaw = math.radians(a[2]+u*(b[2]-a[2]))
    distance = sum(math.dist(k[1], l[1]) for k, l in zip(keys[:i-1], keys[1:i]))
    phase = (distance + u*math.dist(a[1], b[1]))/2.65
    return origin, floor, yaw, phase, a[3], b[3], u*u*(3-2*u)


def step(actor, t, side, forward):
    """短距离前后换步时前后脚依次提起和踩实，避免双脚一起在地面滑。"""
    keys = actor["keys"]
    i, u = pair(keys, t)
    a, b = keys[i-1], keys[i]
    if {a[3], b[3]} & {"air", "run"} or a[2] != b[2]:
        return None
    dist = (vec(*b[1]) - vec(*a[1])) @ forward
    if abs(dist) < .08:
        return None
    p = min(1., max(0., u*1.72 - (0 if side*dist > 0 else .72)))
    old_x = pose(a[3], 0, side)[2]
    new_x = pose(b[3], 0, side)[2] + dist
    return old_x + (new_x-old_x)*p*p*(3-2*p) - u*dist, .094+.128*math.sin(math.pi*p)


def body(scene, actor, blocks, t):
    origin, floor, yaw, phase, a, b, weight = movement(actor, t)
    f = vec(math.cos(yaw),0,-math.sin(yaw))
    side_vec = np.cross(f, UP)
    axes = np.column_stack((f, UP, side_vec))
    tint = color(actor["color"])
    def ball(c, sizes, col):
        scene.shape(c, axes, sizes, col)
    def mix(s):
        return pose(a, phase, s)*(1-weight) + pose(b, phase, s)*weight

    # 只在演员下方存在支撑平面时绘制接触阴影。
    x,y,z = floor
    for center, size, shade in blocks:
        if (abs(center[0]-x) <= size[0]/2 and abs(center[2]-z) <= size[2]/2
                and abs(center[1]+size[1]*.5-y)<.001):
            ball(floor, (.48,.007,.28), color(shade)*.48)
            break
    h, lean = mix(1)[:2]
    hip = origin + UP*h
    shoulder = hip+f*lean+UP*math.sqrt(.475**2-lean**2)
    spine = unit(shoulder-hip)
    trunk = np.column_stack((np.cross(spine, side_vec),spine,side_vec))
    scene.shape(hip+spine*.08, trunk, (.132,.174,.174), DARK)
    scene.shape(hip+spine*.30, trunk, (.143,.259,.218), tint)
    scene.shape(hip+spine*.16, trunk, (.145,.041,.197), WHITE)
    ball(shoulder+UP*.078, (.103,.097,.096), DARK)
    head = shoulder+UP*.213+f*.053
    ball(head, (.157,.177,.146), tint)
    ball(head+f*.090, (.101,.077,.145), DARK)
    ball(head+f*.181, (.037,.022,.063), WHITE)
    for s in (1,-1):
        _, _, fx, fy, wx, wy = mix(s)
        stride = step(actor, t, s, f)
        if stride is not None:
            fx, fy = stride
        root = hip + side_vec*.103*s
        ankle = origin + f*fx + UP*fy + side_vec*.121*s
        knee = bend(root, ankle, .477, f+side_vec*.16*s)
        scene.bone(root,knee,.093,tint*.78)
        scene.bone(knee,ankle,.076,tint)
        ball(knee,(.083,.085,.081),DARK)
        ball(ankle+f*.064-UP*.025,(.154,.072,.073),DARK)
        ball(ankle+f*.021+UP*.033,(.076,.052,.070), WHITE)
        joint = shoulder + side_vec*.205*s
        wrist = joint+UP*wy+f*wx+side_vec*.058*s
        # 弯肘朝下并略微向外，避免前臂穿过躯干。
        elbow = bend(joint, wrist, .322, -UP - f*.56 + side_vec*.46*s)
        ball(joint, (.092,.097,.094), tint)
        scene.bone(joint,elbow,.070,tint*.93)
        ball(elbow,(.065,.067,.067),DARK)
        scene.bone(elbow,wrist,.065,tint)
        ball(wrist,(.067,.071,.068),WHITE if s == 1 else DARK)
    return origin, head


def check_keys(keys, start, end, camera_keys):
    require(isinstance(keys, list) and len(keys) >= 2, "每条轨道至少须有两个关键点")
    last = -1
    for key in keys:
        require(isinstance(key, list) and len(key) == 4, "关键点须有四项")
        at, position, target, last_field = key
        require(last < at <= end and len(position) == 3, "关键点时间需递增，位置需三维坐标")
        last = at
        xyz = [at, *position]
        if camera_keys:
            require(len(target)==3 and 8 <= last_field <= 180, "相机需三维目标点和 8–180 mm 焦距")
            xyz += [*target, last_field]
        else:
            require(last_field in POSES, f"姿态无效：{last_field}")
            xyz.append(target)
        require(all(type(x) in (int,float) and math.isfinite(x) for x in xyz), "轨道参数必须为有限数值")
    require(keys[0][0]==start and keys[-1][0]==end, "镜头时间必须连续，人物轨道需覆盖全片")


def shard_mesh(part):
    """将同一个碗按圆周角切分。硬边剖面、蓝边和圈足随同一块刚体移动。"""
    a,b = part["arc"]
    theta = np.deg2rad(np.linspace(a,b,1+math.ceil((b-a)/6)))
    profile = [(0,.006),(.043,.006),(.043,0),(.052,0),(.052,.011),
               (.08,.025),(.103,.055),(.111,.078),(.112,.086),
               (.106,.086),(.105,.078),(.098,.057),(.075,.03),(.045,.016),(0,.016)]
    pts = np.array([[(r*math.cos(x),h,r*math.sin(x)) for r,h in profile] for x in theta])
    faces, shades = [], []
    def triangle(x,y,z,c):
        n = np.cross(y-x,z-x)
        faces.extend((x,y,z))
        shades.extend([c*(.62+.38*abs(n @ SUN)/max(1e-12,np.linalg.norm(n)))]*3)
    ivory, blue, edge = color("#f7e6c4"),color("#2552ab"),color("#c6a77e")
    for left,right in zip(pts,pts[1:]):
        for j in range(len(profile)-1):
            shade = blue if j in (7,8,9) else ivory
            triangle(left[j],right[j],left[j+1],shade)
            triangle(right[j],right[j+1],left[j+1],shade)
    for side in (pts[0],pts[-1]):
        for j,k in [(0,1),(1,2),(2,3),(3,4),(4,5),(5,6),(6,7)]:
            # 两端沿壁厚闭合，圈足另作封口。
            if j in (1,2,3):
                continue
            u,v = {0:(14,13),4:(13,12),5:(12,11),6:(11,10)}[j]
            triangle(side[j],side[k],side[u],edge)
            triangle(side[k],side[v],side[u],edge)
        for j,k,u,v in [(1,4,13,13),(1,2,4,3),(7,8,10,9)]:
            triangle(side[j],side[k],side[u],edge)
            triangle(side[k],side[v],side[u],edge)
    if "star" in part:
        # 在弧面上沿经纬映射五角星，沿外壁略微偏移以免深度冲突。
        def mark(u, v):
            angle = math.radians(part["star"]) + u / .107
            h = .066 + v
            r = .104 + (h-.055) * (.008/.023)
            return vec(r*math.cos(angle),h,r*math.sin(angle))
        edge_points = []
        for i in range(10):
            angle = i*math.pi/5
            radius = .0105 if i%2==0 else .0047
            edge_points.append(mark(radius*math.sin(angle),radius*math.cos(angle)))
        for u,v in zip(edge_points,edge_points[1:]+edge_points[:1]):
            triangle(mark(0,0),u,v,color("#ec9506"))
    return np.array(faces), np.array(shades)


def shard_position(part, t):
    keys = part["keys"]
    i,f = pair(keys,t)
    f = f*f*(3-2*f)
    pos = (1-f)*np.array(keys[i-1][1]) + f*np.array(keys[i][1])
    return pos


def validate(plan):
    fields(plan, "title duration shots actors blocks ratio shards", "预演")
    require(plan.get("ratio","16:9") in ("16:9","9:16"), "预演支持 16:9 或 9:16")
    length = plan["duration"]
    require(type(length) is int and 4 <= length <= 30, "预演为 4–30 整秒")
    begin = 0
    notes = []
    if length > 10:
        notes.append("预演超过 10 秒，后半段可能偏离，请在自然切点拆分")
    for shot in plan["shots"]:
        finish = shot[-1][0]
        check_keys(shot, begin, finish, True)
        if finish-begin < 3:
            notes.append(f"从 {begin:g} 秒开始的机位不足 3 秒，模型可能漏切")
        begin = finish
    require(begin == length, "机位轨道没有覆盖全片")
    pieces = plan.get("shards", [])
    require(isinstance(pieces,list), "shards 需要数组")
    seen = set()
    has_star = False
    last_angle = 0
    for part in pieces:
        fields(part,"id arc keys star","碎片")
        name = part.get("id")
        require(isinstance(name,str) and name.strip() and name not in seen, "碎片编号重复或为空")
        seen.add(name)
        a,b = part["arc"]
        require(a == last_angle and a < b <= 360, "碎片角度须连续且不重叠")
        if "star" in part:
            require(not has_star and type(part["star"]) in (int,float)
                    and a+6 <= part["star"] <= b-6, "金星标记需唯一，且不能跨断面")
            has_star = True
        last_angle = b
        keys = part["keys"]
        require(len(keys)>=2 and keys[0][0]==0 and keys[-1][0]==length, "碎片轨道需覆盖整段")
        last = -1
        for t,xyz in keys:
            require(len(xyz)==3 and all(type(n) in (int,float) and math.isfinite(n) for n in [t,*xyz])
                    and t>last, "碎片轨道时间或位置错误")
            last=t
    require(not pieces or last_angle == 360, "缺失碎片，须覆盖 360 度")
    require(plan["actors"] or plan["blocks"] or pieces, "需要人物或场景")
    for actor in plan["actors"]:
        fields(actor, "name color keys jumps", "预演人物")
        check_keys(actor["keys"],0,length,False)
        color(actor["color"])
        last = 0
        for a,b in actor.get("jumps", []):
            require(last <= a < b <= length, "腾空时间无效或重叠")
            last = b
    for at,size,shade in plan["blocks"]:
        require(len(at)==len(size)==3 and min(size)>0, "场景方块需要三维中心和正边长")
        color(shade)
    return notes


def render(plan, out, reference=False):
    notes = validate(plan)
    require(out.suffix.lower()==".mp4" and not out.exists(), "请指定新的 .mp4 文件")
    vertical = plan.get("ratio") == "9:16"
    W, H = (1080,1920) if vertical else (1600,900)
    target = ("720:1280" if reference else "1080:1920") if vertical else "1280:720"
    scene = Scene(plan["blocks"], (W,H))
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg","-n","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}",
           "-r",str(FPS),"-i","pipe:0","-an","-vf",f"scale={target}:flags=lanczos:out_color_matrix=bt709",
           "-colorspace","bt709","-pix_fmt","yuv420p","-c:v","libx264","-crf","16",
           "-movflags","+faststart",str(out.resolve())]
    shards = [(part,*shard_mesh(part)) for part in plan.get('shards', [])]
    cropped = {}
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        try:
            for n in range(FPS*plan["duration"]):
                t = n/FPS
                shot = next(k for k in plan["shots"] if t<k[-1][0])
                eye, aim, lens = camera(shot,t)
                forward = unit(aim-eye)
                right = unit(np.cross(forward,UP))
                for part,mesh,shades in shards:
                    scene.parts.append((mesh+shard_position(part,t), shades))
                for actor in plan["actors"]:
                    points = body(scene,actor,plan["blocks"],t)
                    for pt in points:
                        delta = pt-eye
                        z = delta @ forward
                        if (z <= 0 or abs(delta @ right)*lens>z*18
                                or abs(delta @ np.cross(right,forward))*lens>z*18*H/W):
                            cropped.setdefault(actor["name"],[]).append(n)
                            break
                proc.stdin.write(scene.draw(eye,aim,lens).tobytes())
        finally:
            proc.stdin.close()
    require(proc.returncode==0, "FFmpeg 写入失败，检查输出目录和编码器")
    for name, indices in cropped.items():
        notes.append(f"{name} 头部中心或脚下基点在画外 {len(indices)} 帧，首次 {indices[0]/FPS:.2f} 秒，核对是否有意")
    return dict(video=str(out.resolve()), size=target, frames=FPS*plan["duration"], fps=FPS, warnings=notes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("--out", type=Path, help="明确传入新 MP4 路径才在本地渲染，否则仅检查轨道")
    parser.add_argument("--reference", action="store_true", help="输出 720p 模型参考版")
    args = parser.parse_args()
    try:
        scene_plan = load_plan(args.scene)
        info = render(scene_plan, args.out, args.reference) if args.out else dict(warnings=validate(scene_plan))
        print(json.dumps(dict(ok=True, **info), ensure_ascii=False))
    except (ValueError, OSError, TypeError, KeyError, IndexError, StopIteration) as exc:
        print(json.dumps(dict(ok=False, error=str(exc)), ensure_ascii=False))
        sys.exit(1)
