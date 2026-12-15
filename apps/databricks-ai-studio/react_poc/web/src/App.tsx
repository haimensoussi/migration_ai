import { Link, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/shell/AppShell";
import EnterpriseCockpit from "@/pages/EnterpriseCockpit";
import FactoryPortal from "@/pages/FactoryPortal";
import Governance from "@/pages/Governance";
import HakimPage from "@/pages/HakimPage";
import ChatPage from "@/pages/ChatPage";
import ChatMaquette from "@/pages/ChatMaquette";
import Resources from "@/pages/Resources";
import WorkspaceHome from "@/pages/WorkspaceHome";
import WorkspaceCreate from "@/pages/WorkspaceCreate";
import EnterpriseHome from "@/pages/EnterpriseHome";
import { ActionCenter, BusinessCockpits, BusinessPortal, DecisionCenter, Learning } from "@/pages/RunPages";
import { AgentBuilder, AgentEditor, FluxBuilder, PublicationValidation, ToolBuilder } from "@/pages/MakerPages";
import { AlertsPage, MissionsPage, PoliciesPage, ProvidersPage } from "@/pages/OpsPages";
import { EiaFactory } from "@/pages/TeamPages";
import { DomainCockpit } from "@/pages/DomainCockpit";
import { WorkspacePortal } from "@/pages/WorkspacePortal";
import { TransformationPlan } from "@/pages/TransformationPlan";
import { AiWorkforce } from "@/pages/AiWorkforce";
import { AiFactory } from "@/pages/AiFactory";
import {
  AgentMeshIndex, BusinessSkills, Capabilities, EtatPage, GrowCenter, Knowledge, MakerStudio, Marketplace, Monitoring,
  SectorPacks, TransformationPlans,
} from "@/pages/PlatformPages";
import { useStore } from "@/lib/store";

function NotFound() {
  return (
    <p className="text-xs">
      Page introuvable.{" "}
      <Link to="/" className="underline">
        Retour à l'accueil
      </Link>
    </p>
  );
}

export default function App() {
  const { shellError } = useStore();
  return (
    <AppShell>
      {shellError && <p className="mb-3 border-l-2 border-brand-orange pl-2 text-xs">API DISCOVERY indisponible : {shellError}</p>}
      <Routes>
        <Route path="/" element={<EnterpriseHome />} />
        <Route path="/hakim" element={<HakimPage />} />
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/chat/maquette" element={<ChatMaquette />} />
        <Route path="/ai-factory" element={<AiFactory />} />
        <Route path="/workspaces/new" element={<WorkspaceCreate />} />
        <Route path="/workspaces/:id" element={<WorkspaceHome />} />
        <Route path="/workspaces/:id/portal" element={<WorkspacePortal />} />
        {/* RUN */}
        <Route path="/run/cockpit" element={<EnterpriseCockpit />} />
        <Route path="/run/domain-cockpit" element={<DomainCockpit />} />
        <Route path="/run/business-cockpits" element={<BusinessCockpits />} />
        <Route path="/run/decisions" element={<DecisionCenter />} />
        <Route path="/run/actions" element={<ActionCenter />} />
        <Route path="/run/learning" element={<Learning />} />
        <Route path="/run/business-portal" element={<BusinessPortal />} />
        <Route path="/run/missions" element={<MissionsPage />} />
        <Route path="/run/alertes" element={<AlertsPage />} />
        {/* TRANSFORM */}
        <Route path="/transform/factory" element={<FactoryPortal />} />
        <Route path="/transform/plans" element={<TransformationPlans />} />
        <Route path="/transform/plans/:id" element={<TransformationPlan />} />
        <Route path="/transform/plans/:id/workforce" element={<AiWorkforce />} />
        <Route path="/transform/mesh" element={<AgentMeshIndex />} />
        <Route path="/transform/maker" element={<MakerStudio />} />
        <Route path="/transform/skills" element={<BusinessSkills />} />
        <Route path="/transform/maker/agents" element={<AgentBuilder />} />
        <Route path="/transform/maker/agents/:id" element={<AgentEditor />} />
        <Route path="/transform/maker/tools" element={<ToolBuilder />} />
        <Route path="/transform/maker/flux" element={<FluxBuilder />} />
        <Route path="/transform/eia-factory" element={<EiaFactory />} />
        {/* GROW */}
        <Route path="/grow" element={<GrowCenter />} />
        {/* Marketplace, ressources partagées */}
        <Route path="/marketplace" element={<Marketplace />} />
        <Route path="/marketplace/packs" element={<SectorPacks />} />
        <Route path="/resources/knowledge" element={<Knowledge />} />
        <Route path="/resources/:kind" element={<Resources />} />
        {/* Gouvernance */}
        <Route path="/governance" element={<Governance />} />
        <Route path="/governance/capabilities" element={<Capabilities />} />
        <Route path="/governance/monitoring" element={<Monitoring />} />
        <Route path="/governance/validation" element={<PublicationValidation />} />
        <Route path="/governance/policies" element={<PoliciesPage />} />
        <Route path="/governance/providers" element={<ProvidersPage />} />
        <Route path="/etat/:id" element={<EtatPage />} />
        {/* Anciennes routes du POC */}
        <Route path="/cockpit" element={<Navigate to="/run/cockpit" replace />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </AppShell>
  );
}
