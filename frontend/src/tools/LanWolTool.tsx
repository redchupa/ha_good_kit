import { Diagnostic } from '../components/Diagnostic';
import { useText } from '../hooks/language';
import { useState } from 'react';
import { Power, Radio, CheckCircle2, XCircle } from 'lucide-react';
import { MAX_PORTS, parsePorts } from '../utils/ports';

interface PortResult { port: number; open: boolean; latencyMs: number; error?: string }
interface PortReport { host: string; address?: string; results: PortResult[]; openCount: number }

const PORT_PRESETS: [string, number][] = [
  ['HTTP', 80],
  ['HTTPS', 443],
  ['SSH', 22],
  ['MQTT', 1883],
  ['HA', 8123],
  ['SMB', 445],
  ['RDP', 3389],
  ['DNS', 53],
];

export default function LanWolTool() {
  const ui = useText();
  const [host, setHost] = useState('192.168.1.1');
  const [portsText, setPortsText] = useState('80, 443, 8123');
  const [portRes, setPortRes] = useState<PortReport | null>(null);
  const [portErr, setPortErr] = useState('');
  const [portLoading, setPortLoading] = useState(false);
  const [openOnly, setOpenOnly] = useState(false);

  const [mac, setMac] = useState('');
  const [broadcastIp, setBroadcastIp] = useState('255.255.255.255');
  const [wolRes, setWolRes] = useState<string>('');
  const [wolErr, setWolErr] = useState<string>('');

  const togglePreset = (p: number) => {
    const { ports } = parsePorts(portsText);
    const next = ports.includes(p) ? ports.filter(x => x !== p) : [...ports, p];
    setPortsText(next.join(', '));
  };

  const checkPort = async (e: React.FormEvent) => {
    e.preventDefault();
    setPortRes(null);
    setPortErr('');
    const parsed = parsePorts(portsText);
    if (parsed.error) {
      setPortErr(parsed.error);
      return;
    }
    setPortLoading(true);
    try {
      const r = await fetch('./api/port-check', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ host, ports: parsed.ports }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || !Array.isArray(d.results)) setPortErr(d.error || ui('포트 점검 오류', 'Port check failed'));
      else setPortRes(d);
    } catch {
      setPortErr(ui('서버에 연결할 수 없습니다.', 'Could not reach the server.'));
    } finally {
      setPortLoading(false);
    }
  };

  const sendWol = async (e: React.FormEvent) => {
    e.preventDefault();
    setWolRes('');
    setWolErr('');
    const r = await fetch('./api/wol', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mac, broadcastIp, port: 9 }),
    });
    const d = await r.json();
    if (!r.ok) setWolErr(d.error || ui('전송 실패', "Send failed"));
    else setWolRes(ui(`매직패킷 전송 완료 (${d.mac} → ${d.broadcastIp}:${d.port}, ${d.bytes} bytes)`, `Magic packet sent (${d.mac} → ${d.broadcastIp}:${d.port}, ${d.bytes} bytes)`));
  };

  const selected = new Set(parsePorts(portsText).ports);
  const shown = portRes ? portRes.results.filter(r => !openOnly || r.open) : [];

  return (
    <div className="space-y-6">
      {/* TCP Port Check */}
      <section className="space-y-3">
        <h2 className="text-sm font-semibold flex items-center gap-1.5">
          <Radio className="w-4 h-4 text-indigo-500" /> {ui("LAN / 호스트 TCP 포트 연결 점검", "Check a LAN host or TCP port")}
        </h2>
        <form onSubmit={checkPort} className="flex flex-wrap gap-2">
          <input
            value={host}
            onChange={(e) => setHost(e.target.value)}
            placeholder={ui("IP 또는 호스트 (예: 192.168.1.1)", "IP address or host (e.g. 192.168.1.1)")}
            className="flex-1 min-w-[160px] px-3.5 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 font-mono text-sm"
          />
          <input
            value={portsText}
            onChange={(e) => setPortsText(e.target.value)}
            aria-label={ui('포트', 'Ports')}
            placeholder={ui("포트 (예: 22, 80, 8000-8010)", "Ports (e.g. 22, 80, 8000-8010)")}
            className="flex-1 min-w-[200px] px-3.5 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 font-mono text-sm"
          />
          <button
            type="submit"
            disabled={portLoading}
            className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium disabled:opacity-40 cursor-pointer"
          >
            {portLoading ? ui('점검 중...', "Checking...") : ui('포트 점검', "Check ports")}
          </button>
        </form>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          {ui(`원하는 포트를 쉼표로 구분하거나 범위(예: 8000-8010)로 입력하세요. 한 번에 최대 ${MAX_PORTS}개까지 점검합니다. 아래 버튼은 자주 쓰는 포트를 추가·제거합니다.`, `Enter any ports, separated by commas, or ranges such as 8000-8010 (up to ${MAX_PORTS} at once). The buttons below add or remove common ports.`)}
        </p>

        <div className="flex flex-wrap gap-1.5 text-xs">
          {PORT_PRESETS.map(([label, p]) => (
            <button
              key={label}
              type="button"
              onClick={() => togglePreset(p)}
              className={`px-2.5 py-1 rounded-lg cursor-pointer ${selected.has(p) ? 'bg-indigo-600 text-white' : 'bg-slate-100 dark:bg-slate-800 hover:bg-indigo-100 dark:hover:bg-indigo-500/20'}`}
            >
              {label} ({p})
            </button>
          ))}
        </div>

        {portErr && (
          <div className="p-3.5 rounded-xl border text-xs flex items-center gap-2 border-rose-400/40 bg-rose-50 dark:bg-rose-500/15 text-rose-600 dark:text-rose-300">
            <XCircle className="w-4 h-4 shrink-0" /> <Diagnostic text={portErr} />
          </div>
        )}

        {portRes && (
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-medium">
                {ui(`${portRes.host}${portRes.address && portRes.address !== portRes.host ? ` (${portRes.address})` : ''}: ${portRes.results.length}개 중 ${portRes.openCount}개 열림`, `${portRes.host}${portRes.address && portRes.address !== portRes.host ? ` (${portRes.address})` : ''}: ${portRes.openCount} of ${portRes.results.length} open`)}
              </span>
              {portRes.results.length > 1 && (
                <label className="inline-flex items-center gap-1.5 cursor-pointer">
                  <input type="checkbox" checked={openOnly} onChange={(e) => setOpenOnly(e.target.checked)} />
                  {ui('열린 포트만 보기', 'Show open ports only')}
                </label>
              )}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
              {shown.map((r) => (
                <div
                  key={r.port}
                  className={`px-3 py-2 rounded-xl border text-xs flex items-center gap-2 ${
                    r.open
                      ? 'border-emerald-400/40 bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                      : 'border-amber-400/40 bg-amber-50 dark:bg-amber-500/15 text-amber-700 dark:text-amber-300'
                  }`}
                >
                  {r.open ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <XCircle className="w-4 h-4 shrink-0" />}
                  <span className="font-mono font-semibold">{r.port}</span>
                  <span>
                    {r.open
                      ? ui(`열림 (${r.latencyMs}ms)`, `Open (${r.latencyMs} ms)`)
                      : ui(`닫힘 또는 응답 없음 (${r.error || 'timeout'})`, `Closed or no response (${r.error || 'timeout'})`)}
                  </span>
                </div>
              ))}
              {!shown.length && <div className="text-xs text-slate-500">{ui('열린 포트가 없습니다.', 'No open ports.')}</div>}
            </div>
          </div>
        )}
      </section>

      {/* Wake-on-LAN */}
      <section className="space-y-3 pt-5 border-t border-slate-200 dark:border-slate-800">
        <h2 className="text-sm font-semibold flex items-center gap-1.5">
          <Power className="w-4 h-4 text-emerald-500" /> {ui("Wake-on-LAN (원격 PC 전원 켜기)", "Wake-on-LAN (wake a remote PC)")}
        </h2>
        <form onSubmit={sendWol} className="grid grid-cols-1 sm:grid-cols-3 gap-2">
          <input
            value={mac}
            onChange={(e) => setMac(e.target.value)}
            placeholder={ui("MAC 주소 (예: AA:BB:CC:DD:EE:FF)", "MAC address (e.g. AA:BB:CC:DD:EE:FF)")}
            className="px-3.5 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 font-mono text-sm"
          />
          <input
            value={broadcastIp}
            onChange={(e) => setBroadcastIp(e.target.value)}
            placeholder={ui("브로드캐스트 IP (기본 255.255.255.255)", "Broadcast IP (default 255.255.255.255)")}
            className="px-3.5 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 font-mono text-sm"
          />
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium cursor-pointer"
          >
            <Power className="w-4 h-4" /> {ui("WoL 패킷 전송", "Send WoL packet")}
          </button>
        </form>
        {wolRes && <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 text-xs">{wolRes}</div>}
        {wolErr && <div className="p-3 rounded-xl bg-rose-50 dark:bg-rose-500/15 text-rose-600 dark:text-rose-300 text-xs"><Diagnostic text={wolErr} /></div>}
      </section>
    </div>
  );
}
