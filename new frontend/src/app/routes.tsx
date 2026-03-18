import React from "react";
import { createBrowserRouter, Navigate } from "react-router";
import { Layout } from "./components/Layout";
import { Chat } from "./pages/Chat";
import { Activity } from "./pages/Activity";
import { Monitoring } from "./pages/Monitoring";
import { Settings } from "./pages/Settings";
import { Finance } from "./pages/Finance";
import { People } from "./pages/People";
import { Workflows } from "./pages/Workflows";
import { WorkflowBuilder } from "./components/WorkflowBuilder";

export const router = createBrowserRouter([
  {
    path: "/",
    Component: Layout,
    children: [
      { index: true, element: <Navigate to="/chat" replace /> },
      { path: "chat", Component: Chat },
      { path: "activity", Component: Activity },
      { path: "monitoring", Component: Monitoring },
      { path: "people", Component: People },
      { path: "settings", Component: Settings },
      { path: "finance", Component: Finance },
      { path: "workflows", Component: Workflows },
      { path: "workflows/builder", Component: () => <WorkflowBuilder /> },
      { path: "workflows/builder/:id", Component: ({ params }: { params: { id: string } }) => <WorkflowBuilder workflowId={params.id} /> },
      { path: "*", element: <Navigate to="/chat" replace /> },
    ],
  },
]);
