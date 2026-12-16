"use client";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useSession } from "@/components/Session";

export default function Home() {
  const { user } = useSession();
  const router = useRouter();
  useEffect(() => { if (user) router.replace(user.role === "officer" ? "/submit" : "/dashboard"); }, [user, router]);
  return null;
}
