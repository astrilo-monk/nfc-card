import { useQuery } from "@tanstack/react-query";
import { Navigate } from "react-router-dom";
import { Alert, Card, EmptyState, Spinner } from "../../components/ui";
import { api } from "../../lib/api";
import { useMe } from "../../lib/hooks";

export default function AppIndex() {
  const me = useMe();
  const list = useQuery({ queryKey: ["businesses"], queryFn: api.businesses, enabled: !me.data?.is_admin });
  if (me.data?.is_admin) return <Navigate to="/admin" replace />;
  if (list.isPending) return <Spinner />;
  if (list.isError) return <div className="p-6"><Alert tone="red">{list.error.message}</Alert></div>;
  if (!list.data.length) {
    return (
      <div className="grid min-h-dvh place-items-center px-4">
        <Card><EmptyState title="No shop linked to this login yet">Please contact your ReviewPilot provider.</EmptyState></Card>
      </div>
    );
  }
  return <Navigate to={`/app/b/${list.data[0].id}/overview`} replace />;
}
