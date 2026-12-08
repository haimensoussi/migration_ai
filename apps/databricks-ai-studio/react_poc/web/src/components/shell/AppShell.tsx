import type { ReactNode } from "react";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { useLocation } from "react-router-dom";
import { HakimChat } from "@/components/hakim/HakimChat";
import { Sidebar } from "@/components/shell/Sidebar";
import { Topbar } from "@/components/shell/Topbar";
import { useStore } from "@/lib/store";

/** Shell : barre du haut, menu gauche compact, contenu, panneau HAKIM a droite (retractable, redimensionnable). */
export function AppShell({ children }: { children: ReactNode }) {
  const { hakimOpen } = useStore();
  const { pathname } = useLocation();
  const showPanel = hakimOpen && !pathname.startsWith("/hakim");
  return (
    <div className="flex h-full flex-col">
      <Topbar />
      <div className="flex min-h-0 flex-1">
        <Sidebar />
        <PanelGroup direction="horizontal" autoSaveId="dn-layout" className="min-w-0 flex-1">
          <Panel id="main" order={1} minSize={45}>
            <main className="h-full overflow-y-auto px-5 py-4">{children}</main>
          </Panel>
          {showPanel && (
            <>
              <PanelResizeHandle className="w-1.5 border-l border-hair transition-colors hover:border-brand-green data-[resize-handle-state=drag]:border-brand-green" />
              <Panel id="hakim" order={2} defaultSize={28} minSize={20} maxSize={50}>
                <aside className="h-full">
                  <HakimChat variant="panel" />
                </aside>
              </Panel>
            </>
          )}
        </PanelGroup>
      </div>
    </div>
  );
}
