import { useState } from "react";

const c = {
  bg: "#0a0e1a",
  card: "#131830",
  border: "#1e2a4a",
  blue: "#3b82f6",
  purple: "#8b5cf6",
  cyan: "#06b6d4",
  amber: "#f59e0b",
  green: "#10b981",
  red: "#ef4444",
  text: "#e2e8f0",
  dim: "#94a3b8",
  white: "#ffffff",
  line: "#334155",
};

const Tag = ({ x, y, text, color }) => {
  const w = text.length * 6.8 + 16;
  return (
    <g>
      <rect x={x} y={y} width={w} height={21} rx={4}
        fill={color + "15"} stroke={color + "40"} strokeWidth={1} />
      <text x={x + w / 2} y={y + 14.5} textAnchor="middle"
        fill={color} fontSize={9.5} fontFamily="monospace" fontWeight="500">{text}</text>
    </g>
  );
};

const Arrow = ({ x1, y1, x2, y2, color = c.line, label, dashed, bi }) => {
  const angle = Math.atan2(y2 - y1, x2 - x1);
  const h = 7;
  return (
    <g>
      <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={color} strokeWidth={1.5}
        strokeDasharray={dashed ? "5 3" : "none"} opacity={0.65} />
      <polygon points={`${x2},${y2} ${x2 - h * Math.cos(angle - 0.4)},${y2 - h * Math.sin(angle - 0.4)} ${x2 - h * Math.cos(angle + 0.4)},${y2 - h * Math.sin(angle + 0.4)}`}
        fill={color} opacity={0.65} />
      {bi && <polygon points={`${x1},${y1} ${x1 + h * Math.cos(angle - 0.4)},${y1 + h * Math.sin(angle - 0.4)} ${x1 + h * Math.cos(angle + 0.4)},${y1 + h * Math.sin(angle + 0.4)}`}
        fill={color} opacity={0.65} />}
      {label && <text x={(x1 + x2) / 2 + 8} y={(y1 + y2) / 2 - 6} textAnchor="middle"
        fill={c.dim} fontSize={9} fontFamily="system-ui">{label}</text>}
    </g>
  );
};

const DetailPanel = ({ d, onClose }) => {
  if (!d) return null;
  return (
    <div style={{ position: "absolute", inset: 0, background: "rgba(10,14,26,0.88)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 10 }}
      onClick={onClose}>
      <div onClick={e => e.stopPropagation()} style={{
        background: c.card, border: `1px solid ${d.color}`, borderRadius: 14,
        padding: "24px 28px", maxWidth: 440, width: "92%", boxShadow: `0 0 40px ${d.color}22`
      }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
          <h3 style={{ color: d.color, margin: 0, fontSize: 16 }}>{d.title}</h3>
          <span onClick={onClose} style={{ color: c.dim, cursor: "pointer", fontSize: 18 }}>✕</span>
        </div>
        <div style={{ color: c.text, fontSize: 12.5, lineHeight: 1.75 }}>
          {d.items.map((item, i) => (
            <div key={i} style={{ marginBottom: 8 }}>
              <span style={{ color: d.color, fontWeight: 600, fontFamily: "monospace" }}>{item.k}</span>
              <span style={{ color: c.dim }}> — {item.v}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

const details = {
  sdk: {
    title: "Sandbox SDK / Client",
    color: c.blue,
    items: [
      { k: "Python SDK", v: "pip install agent-sandbox，agent 框架直接 import 使用" },
      { k: "Go SDK", v: "Go client library，适合高性能 agent runtime" },
      { k: "REST/gRPC", v: "语言无关的接口，任何框架都能接入" },
      { k: "用法示例", v: "sb = Sandbox.create('android') → sb.execute('tap', {x,y}) → sb.screenshot()" },
    ],
  },
  api: {
    title: "Sandbox API Gateway",
    color: c.amber,
    items: [
      { k: "认证鉴权", v: "API Key / Token 认证，限制调用方权限" },
      { k: "请求路由", v: "根据 sandbox_type 路由到对应的 runtime adapter" },
      { k: "限流 & 审计", v: "rate limiting + 对所有 action 的审计日志" },
      { k: "WebSocket", v: "支持 streaming 输出（屏幕流、日志流）" },
    ],
  },
  protocol: {
    title: "统一 Sandbox Protocol",
    color: c.amber,
    items: [
      { k: "Lifecycle", v: "Create / Destroy / Pause / Resume sandbox 实例" },
      { k: "Capability", v: "DiscoverCapabilities → sandbox 告诉调用方自己能做什么" },
      { k: "Execute", v: "ExecuteAction(type, params) → result，统一的 action 接口" },
      { k: "Observe", v: "Screenshot / GetUITree / ReadFile / GetLogs" },
      { k: "Permission", v: "运行时权限协商：allow / deny / ask_user" },
      { k: "State", v: "Snapshot / Rollback / GetState" },
    ],
  },
  dockerAdapter: {
    title: "Docker Adapter",
    color: c.cyan,
    items: [
      { k: "上报能力", v: "shell_exec, file_ops, network, vnc_screen, browser_cdp" },
      { k: "Shell执行", v: "ExecuteAction('shell', {cmd}) → 容器内 exec" },
      { k: "文件操作", v: "基于 overlay-fs，支持 snapshot/rollback" },
      { k: "屏幕获取", v: "通过 VNC 或 headless browser 截图" },
      { k: "隔离实现", v: "namespace + cgroup + seccomp-bpf" },
    ],
  },
  androidAdapter: {
    title: "Android Adapter",
    color: c.green,
    items: [
      { k: "上报能力", v: "ui_automation, intent, file_scoped, screen_capture" },
      { k: "UI操作", v: "ExecuteAction('tap', {x,y}) → AccessibilityService 执行" },
      { k: "Intent", v: "ExecuteAction('open_app', {pkg}) → 发送 Intent" },
      { k: "屏幕获取", v: "MediaProjection API 截图/录屏" },
      { k: "隔离实现", v: "SELinux + App Sandbox + Binder 拦截" },
      { k: "通信方式", v: "ADB / WebSocket bridge 连接设备" },
    ],
  },
};

export default function SandboxArch() {
  const [detail, setDetail] = useState(null);
  const W = 880, H = 740;
  const click = (key) => () => setDetail(details[key]);

  return (
    <div style={{ width: "100%", maxWidth: 900, margin: "0 auto", position: "relative", fontFamily: "system-ui, sans-serif" }}>
      <div style={{ padding: "16px 0 6px", textAlign: "center" }}>
        <h2 style={{ color: c.white, margin: "0 0 4px", fontSize: 19, fontWeight: 700 }}>
          Sandbox 架构 — 对外暴露接口视角
        </h2>
        <p style={{ color: c.dim, margin: 0, fontSize: 11.5 }}>点击模块查看详情 · 沙箱不含 Agent 逻辑，只提供执行环境</p>
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", background: c.bg, borderRadius: 14 }}>

        {/* ===== External Agent Frameworks (outside sandbox) ===== */}
        <text x={440} y={28} textAnchor="middle" fill={c.dim} fontSize={10.5} fontWeight="600" letterSpacing="1.2">
          ▲ EXTERNAL — AGENT FRAMEWORKS（不属于沙箱）
        </text>

        <rect x={60} y={40} width={150} height={42} rx={8}
          fill={c.blue + "10"} stroke={c.blue + "33"} strokeWidth={1} strokeDasharray="5 3" />
        <text x={135} y={65} textAnchor="middle" fill={c.blue} fontSize={12} fontFamily="monospace" opacity={0.7}>LangGraph</text>

        <rect x={240} y={40} width={150} height={42} rx={8}
          fill={c.blue + "10"} stroke={c.blue + "33"} strokeWidth={1} strokeDasharray="5 3" />
        <text x={315} y={65} textAnchor="middle" fill={c.blue} fontSize={12} fontFamily="monospace" opacity={0.7}>Claude Agent</text>

        <rect x={420} y={40} width={150} height={42} rx={8}
          fill={c.blue + "10"} stroke={c.blue + "33"} strokeWidth={1} strokeDasharray="5 3" />
        <text x={495} y={65} textAnchor="middle" fill={c.blue} fontSize={12} fontFamily="monospace" opacity={0.7}>AutoGPT</text>

        <rect x={600} y={40} width={150} height={42} rx={8}
          fill={c.blue + "10"} stroke={c.blue + "33"} strokeWidth={1} strokeDasharray="5 3" />
        <text x={675} y={65} textAnchor="middle" fill={c.blue} fontSize={12} fontFamily="monospace" opacity={0.7}>Custom Agent</text>

        {/* Arrows from agents to SDK */}
        <Arrow x1={135} y1={82} x2={300} y2={120} color={c.blue} dashed />
        <Arrow x1={315} y1={82} x2={380} y2={120} color={c.blue} dashed />
        <Arrow x1={495} y1={82} x2={460} y2={120} color={c.blue} dashed />
        <Arrow x1={675} y1={82} x2={560} y2={120} color={c.blue} dashed />

        {/* ===== SANDBOX BOUNDARY ===== */}
        <rect x={40} y={108} width={800} height={610} rx={16}
          fill="none" stroke={c.amber + "55"} strokeWidth={2} />
        <rect x={280} y={98} width={320} height={22} rx={6} fill={c.bg} />
        <text x={440} y={114} textAnchor="middle" fill={c.amber} fontSize={12} fontWeight="700" letterSpacing="1">
          SANDBOX SYSTEM BOUNDARY
        </text>

        {/* ===== SDK Layer ===== */}
        <g style={{ cursor: "pointer" }} onClick={click("sdk")}>
          <rect x={170} y={130} width={540} height={50} rx={10}
            fill={c.card} stroke={c.blue} strokeWidth={1.5} />
          <text x={440} y={152} textAnchor="middle" fill={c.blue} fontSize={13} fontWeight="700">
            Sandbox SDK（Python / Go / REST / gRPC）
          </text>
          <text x={440} y={168} textAnchor="middle" fill={c.dim} fontSize={9.5}>
            Agent 框架的唯一接入点 → import sandbox → sb.execute() → sb.screenshot()
          </text>
        </g>

        <Arrow x1={440} y1={180} x2={440} y2={204} color={c.amber} bi />

        {/* ===== API Gateway ===== */}
        <g style={{ cursor: "pointer" }} onClick={click("api")}>
          <rect x={170} y={204} width={540} height={44} rx={10}
            fill={c.card} stroke={c.amber} strokeWidth={1.5} />
          <text x={440} y={231} textAnchor="middle" fill={c.amber} fontSize={13} fontWeight="700">
            API Gateway（认证 · 路由 · 限流 · 审计 · WebSocket）
          </text>
        </g>

        <Arrow x1={440} y1={248} x2={440} y2={270} color={c.amber} bi />

        {/* ===== Protocol Layer ===== */}
        <g style={{ cursor: "pointer" }} onClick={click("protocol")}>
          <rect x={100} y={270} width={680} height={105} rx={12}
            fill={c.card} stroke={c.amber} strokeWidth={1.5} strokeDasharray="6 3" />
          <text x={440} y={296} textAnchor="middle" fill={c.amber} fontSize={13} fontWeight="700">
            Sandbox Protocol（统一抽象接口）
          </text>

          <Tag x={125} y={306} text="Lifecycle" color={c.amber} />
          <Tag x={215} y={306} text="Capability" color={c.amber} />
          <Tag x={320} y={306} text="Execute" color={c.amber} />
          <Tag x={410} y={306} text="Observe" color={c.amber} />
          <Tag x={498} y={306} text="Permission" color={c.amber} />
          <Tag x={610} y={306} text="State" color={c.amber} />

          <text x={140} y={350} fill={c.dim} fontSize={9} fontFamily="monospace" opacity={0.7}>
            {"ExecuteAction(sandbox_id, action_type, params) → ActionResult{status, output, screenshot}"}
          </text>
          <text x={140} y={364} fill={c.dim} fontSize={9} fontFamily="monospace" opacity={0.7}>
            {"DiscoverCapabilities(sandbox_id) → Capabilities{supported_actions[], permissions[]}"}
          </text>
        </g>

        {/* Arrows: Protocol → Adapters */}
        <Arrow x1={300} y1={375} x2={230} y2={416} color={c.cyan} />
        <Arrow x1={580} y1={375} x2={650} y2={416} color={c.green} />

        {/* ===== Docker Adapter ===== */}
        <g style={{ cursor: "pointer" }} onClick={click("dockerAdapter")}>
          <rect x={80} y={416} width={320} height={80} rx={10}
            fill={c.card} stroke={c.cyan} strokeWidth={1.5} />
          <text x={240} y={440} textAnchor="middle" fill={c.cyan} fontSize={12} fontWeight="700">Docker Adapter</text>
          <Tag x={105} y={450} text="ShellExec" color={c.cyan} />
          <Tag x={195} y={450} text="FileOps" color={c.cyan} />
          <Tag x={270} y={450} text="VNC/CDP" color={c.cyan} />
          <Tag x={105} y={474} text="ContainerMgr" color={c.cyan} />
          <Tag x={225} y={474} text="SnapshotMgr" color={c.cyan} />
        </g>

        {/* ===== Android Adapter ===== */}
        <g style={{ cursor: "pointer" }} onClick={click("androidAdapter")}>
          <rect x={480} y={416} width={320} height={80} rx={10}
            fill={c.card} stroke={c.green} strokeWidth={1.5} />
          <text x={640} y={440} textAnchor="middle" fill={c.green} fontSize={12} fontWeight="700">Android Adapter</text>
          <Tag x={505} y={450} text="A11yBridge" color={c.green} />
          <Tag x={608} y={450} text="IntentBridge" color={c.green} />
          <Tag x={505} y={474} text="ADB/WS" color={c.green} />
          <Tag x={588} y={474} text="MediaProjection" color={c.green} />
        </g>

        {/* Future adapter slot */}
        <rect x={405} y={436} width={70} height={40} rx={8}
          fill="none" stroke={c.dim + "44"} strokeWidth={1} strokeDasharray="4 3" />
        <text x={440} y={460} textAnchor="middle" fill={c.dim} fontSize={10} opacity={0.5}>+ More</text>

        {/* Arrows: Adapters → Runtimes */}
        <Arrow x1={240} y1={496} x2={240} y2={528} color={c.cyan} />
        <Arrow x1={640} y1={496} x2={640} y2={528} color={c.green} />

        {/* ===== Docker Runtime ===== */}
        <rect x={80} y={528} width={320} height={100} rx={10}
          fill={c.cyan + "08"} stroke={c.cyan + "33"} strokeWidth={1} />
        <text x={240} y={550} textAnchor="middle" fill={c.cyan} fontSize={11} fontWeight="600">Container Runtime</text>

        <rect x={100} y={560} width={70} height={28} rx={5} fill={c.cyan + "10"} stroke={c.cyan + "30"} strokeWidth={1} />
        <text x={135} y={578} textAnchor="middle" fill={c.cyan} fontSize={8.5} fontFamily="monospace">namespace</text>
        <rect x={180} y={560} width={55} height={28} rx={5} fill={c.cyan + "10"} stroke={c.cyan + "30"} strokeWidth={1} />
        <text x={207} y={578} textAnchor="middle" fill={c.cyan} fontSize={8.5} fontFamily="monospace">cgroup</text>
        <rect x={245} y={560} width={60} height={28} rx={5} fill={c.cyan + "10"} stroke={c.cyan + "30"} strokeWidth={1} />
        <text x={275} y={578} textAnchor="middle" fill={c.cyan} fontSize={8.5} fontFamily="monospace">seccomp</text>
        <rect x={315} y={560} width={65} height={28} rx={5} fill={c.cyan + "10"} stroke={c.cyan + "30"} strokeWidth={1} />
        <text x={347} y={578} textAnchor="middle" fill={c.cyan} fontSize={8.5} fontFamily="monospace">overlay</text>

        <rect x={100} y={596} width={280} height={24} rx={5} fill={c.cyan + "08"} stroke={c.cyan + "22"} strokeWidth={1} />
        <text x={240} y={612} textAnchor="middle" fill={c.cyan} fontSize={9} fontFamily="monospace" opacity={0.6}>Linux Kernel</text>

        {/* ===== Android Runtime ===== */}
        <rect x={480} y={528} width={320} height={100} rx={10}
          fill={c.green + "08"} stroke={c.green + "33"} strokeWidth={1} />
        <text x={640} y={550} textAnchor="middle" fill={c.green} fontSize={11} fontWeight="600">Android Device</text>

        <rect x={500} y={560} width={60} height={28} rx={5} fill={c.green + "10"} stroke={c.green + "30"} strokeWidth={1} />
        <text x={530} y={578} textAnchor="middle" fill={c.green} fontSize={8.5} fontFamily="monospace">SELinux</text>
        <rect x={570} y={560} width={50} height={28} rx={5} fill={c.green + "10"} stroke={c.green + "30"} strokeWidth={1} />
        <text x={595} y={578} textAnchor="middle" fill={c.green} fontSize={8.5} fontFamily="monospace">Binder</text>
        <rect x={630} y={560} width={55} height={28} rx={5} fill={c.green + "10"} stroke={c.green + "30"} strokeWidth={1} />
        <text x={657} y={578} textAnchor="middle" fill={c.green} fontSize={8.5} fontFamily="monospace">A11y</text>
        <rect x={695} y={560} width={85} height={28} rx={5} fill={c.green + "10"} stroke={c.green + "30"} strokeWidth={1} />
        <text x={737} y={578} textAnchor="middle" fill={c.green} fontSize={8.5} fontFamily="monospace">Permissions</text>

        <rect x={500} y={596} width={280} height={24} rx={5} fill={c.green + "08"} stroke={c.green + "22"} strokeWidth={1} />
        <text x={640} y={612} textAnchor="middle" fill={c.green} fontSize={9} fontFamily="monospace" opacity={0.6}>Linux Kernel (Android)</text>

        {/* ===== Connection label ===== */}
        <text x={440} y={550} textAnchor="middle" fill={c.dim} fontSize={9} opacity={0.5}>ADB / USB / Wi-Fi</text>
        <line x1={400} y1={555} x2={480} y2={555} stroke={c.dim} strokeWidth={1} strokeDasharray="3 3" opacity={0.3} />

        {/* Key insight annotation */}
        <rect x={100} y={648} width={680} height={55} rx={10}
          fill={c.amber + "08"} stroke={c.amber + "25"} strokeWidth={1} />
        <text x={440} y={668} textAnchor="middle" fill={c.amber} fontSize={11} fontWeight="600">
          核心原则：沙箱 = 被动的执行环境，不包含任何 Agent 决策逻辑
        </text>
        <text x={440} y={686} textAnchor="middle" fill={c.dim} fontSize={10}>
          Agent 通过 SDK 调用沙箱 → 沙箱执行 action 并返回结果 → Agent 自行决定下一步
        </text>

      </svg>

      {detail && <DetailPanel d={detail} onClose={() => setDetail(null)} />}
    </div>
  );
}
