import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/AppLayout";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, ErrorState, Loading } from "@/components/ui/misc";
import { CATEGORY_LABELS, fmtDate, fmtScore } from "@/lib/utils";

interface Stats { users: number; new_users_7d: number; resumes: number; interviews_by_status: Record<string, number>; interviews_by_category: Record<string, number>; interviews_7d: number; average_score: number | null }
interface AdminUser { id: string; email: string; full_name: string; role: string; is_active: boolean; created_at: string; interviews: number }

export default function Admin() {
  const qc = useQueryClient();
  const stats = useQuery({ queryKey: ["admin-stats"], queryFn: () => api<Stats>("/api/admin/stats") });
  const users = useQuery({ queryKey: ["admin-users"], queryFn: () => api<AdminUser[]>("/api/admin/users") });
  const patch = useMutation({ mutationFn: ({ id, body }: { id: string; body: object }) => api(`/api/admin/users/${id}`, { method: "PATCH", json: body }), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-users"] }) });
  const retention = useMutation({ mutationFn: () => api<{ interviews_deleted: number; resumes_deleted: number }>("/api/admin/retention/run", { method: "POST" }) });
  if (stats.isLoading || users.isLoading) return <Loading />;
  if (stats.isError || users.isError) return <ErrorState message="Couldn't load admin data." />;
  const s = stats.data!;
  return (
    <div className="space-y-6">
      <PageHeader title="Admin" description="Platform health. Admins see account-level data only, never candidates' transcripts or resumes."
        actions={<Button variant="outline" loading={retention.isPending} onClick={() => retention.mutate()}>Run retention cleanup</Button>} />
      {retention.data && <p className="text-sm text-muted-foreground">Deleted {retention.data.interviews_deleted} interviews and {retention.data.resumes_deleted} resumes past their retention period.</p>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[["Users", s.users, `+${s.new_users_7d} this week`], ["Interviews (7d)", s.interviews_7d, `${s.interviews_by_status.completed ?? 0} completed overall`], ["Resumes", s.resumes, "parsed"], ["Avg score", fmtScore(s.average_score), "estimate"]].map(([k, v, sub]) => (
          <Card key={k as string}><CardHeader><CardDescription>{k}</CardDescription><CardTitle className="text-3xl">{v}</CardTitle></CardHeader><CardContent className="text-xs text-muted-foreground">{sub}</CardContent></Card>
        ))}
      </div>
      <Card><CardHeader><CardTitle>Interviews by category</CardTitle></CardHeader><CardContent className="flex flex-wrap gap-2">
        {Object.entries(s.interviews_by_category).map(([k, v]) => <Badge key={k} variant="secondary">{CATEGORY_LABELS[k] ?? k}: {v}</Badge>)}
      </CardContent></Card>
      <Card><CardHeader><CardTitle>Users</CardTitle></CardHeader><CardContent className="overflow-x-auto">
        <table className="w-full text-sm"><thead className="text-left text-muted-foreground"><tr><th className="py-2">Name</th><th>Email</th><th>Role</th><th>Joined</th><th className="text-right">Interviews</th><th /></tr></thead>
          <tbody>{users.data!.map((u) => (
            <tr key={u.id} className="border-t"><td className="py-2">{u.full_name}</td><td>{u.email}</td><td><Badge variant={u.role === "admin" ? "default" : "secondary"}>{u.role}</Badge></td><td>{fmtDate(u.created_at)}</td><td className="text-right">{u.interviews}</td>
              <td className="text-right"><Button size="sm" variant={u.is_active ? "outline" : "default"} onClick={() => patch.mutate({ id: u.id, body: { is_active: !u.is_active } })}>{u.is_active ? "Disable" : "Enable"}</Button></td></tr>
          ))}</tbody></table>
      </CardContent></Card>
    </div>
  );
}
