import { FlaskConical } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { CompletionTrend, ControlStatusChart, RiskDistribution } from "../components/charts";
import { RiskCell } from "../components/risk";
import { Empty, LoadError, Loading, Notice, PageHeader, Panel } from "../components/ui";
import { useApi } from "../lib/api";
import { ago, label } from "../lib/format";
import type { ControlStatus, Rating } from "../lib/types";

interface Data {
  totals: Record<string, number | null>; assessment_status: Record<string, number>; completion_rate: number;
  trend: { month: string; assigned: number; completed: number }[]; controls: ({ key: string; name: string } & Record<ControlStatus, number>)[];
  attention: { vendor_id: string; company_name: string; reasons: string[]; rating: Rating | null }[];
  activity: { id: string; summary: string; by: string; at: string; vendor_id: string | null }[]; ai: { is_simulated: boolean };
}

export default function Dashboard() {
  const { data, error, reload } = useApi<Data>("/dashboard");
  const go = useNavigate();
  if (error) return <LoadError message={error} retry={reload} />;
  if (!data) return <Loading />;
  const t = data.totals, total = Object.values(data.assessment_status).reduce((a, b) => a + b, 0);
  const figures: [string, number | null, string][] = [
    ["Total vendors", t.vendors, "/vendors"], ["Assessed vendors", t.assessed, "/vendors?assessment_status=completed"],
    ["Pending assessments", t.pending_assessments, "/assessments"], ["High-risk vendors", t.high, "/vendors?risk_level=high"],
    ["Medium-risk vendors", t.medium, "/vendors?risk_level=medium"], ["Low-risk vendors", t.low, "/vendors?risk_level=low"],
  ];
  return (
    <>
      <PageHeader title="Dashboard" sub={t.average_risk == null ? "No vendor has a risk score yet." : `Average risk score across rated vendors is ${t.average_risk} out of 100.`} />
      {data.ai.is_simulated && <Notice icon={FlaskConical}>Analysis results come from a rule-based simulator, not an AI model. Connect Amazon Bedrock to use real AI analysis.</Notice>}
      <div className="panel mb-5 grid grid-cols-2 overflow-hidden sm:grid-cols-3 xl:grid-cols-6">
        {figures.map(([name, n, to]) => (
          <Link key={name} to={to} className="-mr-px -mb-px border-r border-b border-line px-5 py-4 transition-colors hover:bg-blue-wash focus-visible:z-10">
            <span className="num block text-3xl font-bold tracking-tight">{n}</span><span className="text-sm text-muted">{name}</span>
          </Link>
        ))}
      </div>
      <div className="grid gap-5 lg:grid-cols-3">
        <Panel title="Risk distribution" sub="Select a bar to see those vendors"><RiskDistribution totals={t} onPick={(l) => go(`/vendors?risk_level=${l}`)} /></Panel>
        <Panel title="Assigned and completed" sub="Assessments per month"><CompletionTrend data={data.trend} /></Panel>
        <Panel title="Assessment completion" sub={`${data.completion_rate}% of ${total} assessments are completed`}>
          <ul className="space-y-3 pt-1">
            {Object.entries(data.assessment_status).map(([k, n]) => (
              <li key={k}>
                <div className="mb-1 flex justify-between text-sm"><span>{label(k)}</span><span className="num font-semibold">{n}</span></div>
                <div className="h-1.5 rounded-sm bg-[#e3e8ef]"><div className="h-full rounded-sm bg-blue" style={{ width: `${total ? (100 * n) / total : 0}%` }} /></div>
              </li>
            ))}
          </ul>
        </Panel>
        <Panel title="Vendors requiring attention" className="lg:col-span-2" flush>
          {data.attention.length === 0 ? <Empty title="Nothing needs attention">Overdue questionnaires, pending reviews and high-risk vendors appear here.</Empty> : (
            <ul className="divide-y divide-line border-t border-line">
              {data.attention.map((v) => (
                <li key={v.vendor_id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 px-5 py-3">
                  <div className="min-w-0 flex-1 basis-64"><Link to={`/vendors/${v.vendor_id}`} className="link">{v.company_name}</Link><p className="text-sm text-muted">{v.reasons.join(". ")}</p></div>
                  <RiskCell r={v.rating} />
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title="Recent activity" flush>
          {data.activity.length === 0 ? <Empty title="No activity yet" /> : (
            <ul className="divide-y divide-line border-t border-line">
              {data.activity.map((a) => <li key={a.id} className="px-5 py-2.5"><p className="leading-snug">{a.summary}</p><p className="text-sm text-muted">{ago(a.at)}{a.by && `, ${a.by}`}</p></li>)}
            </ul>
          )}
        </Panel>
        <Panel title="Control status across rated vendors" sub="Number of vendors in each status, from their latest completed assessment" className="lg:col-span-3">
          {data.controls.length ? <ControlStatusChart data={data.controls} /> : <Empty title="No completed assessments yet" />}
        </Panel>
      </div>
    </>
  );
}
