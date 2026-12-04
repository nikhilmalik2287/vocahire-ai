import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <div className="grid min-h-[60vh] place-items-center text-center">
      <div><p className="text-6xl font-semibold text-primary">404</p><p className="mt-2 text-muted-foreground">This page doesn't exist.</p><Link to="/dashboard"><Button className="mt-6">Go to dashboard</Button></Link></div>
    </div>
  );
}
