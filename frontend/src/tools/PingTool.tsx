import { Diagnostic } from '../components/Diagnostic';
import { useText } from '../hooks/language';
import { useState } from 'react';
import { Activity, CheckCircle2, XCircle } from 'lucide-react';

interface PingReply { seq: number; timeMs: number | null; ttl?: number | null }
interface PingReport {
  host: string;
  address: string;
  method: string;
  sent: number;
  received: number;
  lossPct: number;
  minMs: number | null;
  avgMs: number | null;
  maxMs: number | null;
  replies: PingReply[];
}

const QUICK_HOSTS = ['192.168.1.1', '8.8.8.8', '1.1.1.1'];
const fmt = (v: number | null) => (v == null ? '-' : `${v.toFixed(v < 10 ? 2 : 1)} ms`);

export default function PingTool() {
  const ui = useText();
  const [host, setHost] = useState('192.168.1.1');
  const [count, setCount] = useState(4);
  const [res, setRes] = useState<PingReport | null>(null);
  const [err, setErr] = useState('');
  const [loading, setLoading] = useState(false);

  const run = async (e: React.FormEvent) => {
    e.preventDefault();
    setRes(null);
    setErr('');
    setLoading(true);
    try {
      const r = await fetch('./api/ping', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ host, count }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || !Array.isArray(d.replies)) setErr(d.error || ui('핑 실패', 'Ping failed'));
      else setRes(d);
    } catch {
      setErr(ui('서버에 연결할 수 없습니다.', 'Could not reach the server.'));
    } finally {
      setLoading(false);
    }
  };

  const ok = res && res.received > 0;

  return (
    <div className="space-y-4">
      <form onSubmit={run} className="flex flex-wrap gap-2">
        <input
          value={host}
          onChange={(e) => setHost(e.target.value)}
          placeholder={ui('IP 또는 호스트 (예: 192.168.1.1, google.com)', 'IP address or host (e.g. 192.168.1.1, google.com)')}
          className="flex-1 min-w-[200px] px-3.5 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 font-mono text-sm"
        />
        <select
          value={count}
          onChange={(e) => setCount(Number(e.target.value))}
          aria-label={ui('횟수', 'Count')}
          className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-sm"
        >
          {[1, 4, 10].map((n) => (
            <option key={n} value={n}>{ui(`${n}회`, `${n}×`)}</option>
          ))}
        </select>
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium disabled:opacity-40 cursor-pointer"
        >
          <Activity className="w-4 h-4" /> {loading ? ui('핑 보내는 중...', 'Pinging...') : ui('핑 보내기', 'Ping')}
        </button>
      </form>

      <div className="flex flex-wrap gap-1.5 text-xs">
        {QUICK_HOSTS.map((h) => (
          <button
            key={h}
            type="button"
            onClick={() => setHost(h)}
            className="px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-indigo-100 dark:hover:bg-indigo-500/20 cursor-pointer font-mono"
          >
            {h}
          </button>
        ))}
      </div>
      <p className="text-xs text-slate-500 dark:text-slate-400">
        {ui('Home Assistant 서버에서 ICMP 에코(핑)를 보냅니다. 기기가 핑에 응답하지 않도록 설정되어 있으면 켜져 있어도 응답 없음으로 나올 수 있습니다.', 'Sends ICMP echo requests from the Home Assistant server. Devices that ignore ping can show no reply even when they are on.')}
      </p>

      {err && (
        <div className="p-3.5 rounded-xl border text-xs flex items-center gap-2 border-rose-400/40 bg-rose-50 dark:bg-rose-500/15 text-rose-600 dark:text-rose-300">
          <XCircle className="w-4 h-4 shrink-0" /> <Diagnostic text={err} />
        </div>
      )}

      {res && (
        <div className="space-y-2">
          <div
            className={`p-3.5 rounded-xl border text-xs flex items-center gap-2 ${
              ok
                ? 'border-emerald-400/40 bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                : 'border-amber-400/40 bg-amber-50 dark:bg-amber-500/15 text-amber-700 dark:text-amber-300'
            }`}
          >
            {ok ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <XCircle className="w-4 h-4 shrink-0" />}
            <span>
              {ui(
                `${res.host}${res.address !== res.host ? ` (${res.address})` : ''}: ${res.sent}회 중 ${res.received}회 응답, 손실 ${res.lossPct}% · 최소 ${fmt(res.minMs)} / 평균 ${fmt(res.avgMs)} / 최대 ${fmt(res.maxMs)}`,
                `${res.host}${res.address !== res.host ? ` (${res.address})` : ''}: ${res.received} of ${res.sent} replied, ${res.lossPct}% loss · min ${fmt(res.minMs)} / avg ${fmt(res.avgMs)} / max ${fmt(res.maxMs)}`,
              )}
            </span>
          </div>
          <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 p-3 font-mono text-xs space-y-0.5">
            {res.replies.map((r) => (
              <div key={r.seq}>
                {r.timeMs == null
                  ? ui(`seq=${r.seq} 응답 없음`, `seq=${r.seq} no reply`)
                  : `seq=${r.seq}${r.ttl != null ? ` ttl=${r.ttl}` : ''} time=${fmt(r.timeMs)}`}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
