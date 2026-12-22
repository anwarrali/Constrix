import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  Activity,
  ArrowDown,
  ArrowRight,
  Banknote,
  Bell,
  Bot,
  BriefcaseBusiness,
  Building2,
  CalendarClock,
  Camera,
  Check,
  CheckCircle2,
  ChevronRight,
  CircleUserRound,
  ClipboardList,
  Cloud,
  FileCheck2,
  FileText,
  FolderSearch,
  Gauge,
  HardHat,
  KeyRound,
  Languages,
  Layers3,
  LockKeyhole,
  MessageSquareText,
  Mic2,
  Network,
  RefreshCw,
  SearchCheck,
  Server,
  ShieldCheck,
  Smartphone,
  Sparkles,
  TriangleAlert,
  UserCog,
  Workflow,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import { ROUTES } from "../../utils/constants";
import { ConstrixLogo } from "../../components/brand/ConstrixLogo";
import "./landing.css";

const useCopy = () => {
  const { t } = useTranslation();
  const list = (key: string) =>
    t(key, { returnObjects: true }) as unknown as string[];
  return { t, list };
};

type IconCardProps = {
  icon: LucideIcon;
  title: string;
  label?: string;
  children?: ReactNode;
  tone?: "navy" | "amber" | "green" | "red" | "blue";
  className?: string;
};

const toneClasses = {
  navy: "bg-primary/10 text-primary",
  amber: "bg-accent/10 text-accent",
  green: "bg-wash-verified text-state-verified",
  red: "bg-wash-overdue text-state-overdue",
  blue: "bg-wash-progress text-state-progress",
};

const IconCard = ({
  icon: Icon,
  title,
  label,
  children,
  tone = "navy",
  className = "",
}: IconCardProps) => (
  <article className={`landing-card ${className}`}>
    <div className={`inline-flex rounded-xl p-2.5 ${toneClasses[tone]}`}>
      <Icon size={20} />
    </div>
    {label && (
      <div className="mt-4 text-[11px] font-bold uppercase tracking-[0.18em] text-muted-foreground">
        {label}
      </div>
    )}
    <h3 className="mt-2 text-base font-bold">{title}</h3>
    {children}
  </article>
);

const SectionHeading = ({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description?: string;
}) => (
  <div className="mx-auto mb-10 max-w-3xl text-center md:mb-14">
    <div className="section-kicker">{eyebrow}</div>
    <h2 className="mt-4 text-3xl font-extrabold tracking-tight md:text-4xl">
      {title}
    </h2>
    {description && (
      <p className="mx-auto mt-4 max-w-2xl leading-relaxed text-muted-foreground">
        {description}
      </p>
    )}
  </div>
);

const FlowArrow = ({
  vertical = false,
  label,
}: {
  vertical?: boolean;
  label?: string;
}) => (
  <div className={`flow-arrow ${vertical ? "flow-arrow-vertical" : ""}`}>
    {label && <span>{label}</span>}
    {vertical ? (
      <ArrowDown size={19} />
    ) : (
      <ArrowRight size={19} className="rtl-flip" />
    )}
  </div>
);

const ArchitectureDiagram = () => {
  const { t, list } = useCopy();
  return (
    <section id="architecture" className="landing-section scroll-mt-20">
      <div className="landing-container">
        <SectionHeading
          eyebrow={t("landing.architecture.eyebrow")}
          title={t("landing.architecture.title")}
          description={t("landing.architecture.description")}
        />
        <div className="architecture-shell">
          <div className="architecture-interface">
            <div className="browser-mini">
              <div className="browser-bar">
                <i />
                <i />
                <i />
                <span />
              </div>
              <div className="grid grid-cols-[72px_1fr] gap-3 p-4">
                <div className="rounded-lg bg-primary/10" />
                <div className="space-y-2">
                  <div className="h-9 rounded-lg bg-muted" />
                  <div className="grid grid-cols-3 gap-2">
                    <i />
                    <i />
                    <i />
                  </div>
                </div>
              </div>
            </div>
            <div>
              <span className="node-label">
                {t("landing.architecture.managementInterface")}
              </span>
              <h3>{t("landing.architecture.webPlatform")}</h3>
              <p>{t("landing.architecture.webPlatformRoles")}</p>
            </div>
          </div>
          <FlowArrow vertical label={t("landing.architecture.secureApi")} />
          <div className="backend-node">
            <div className="flex items-center justify-center gap-3">
              <Server size={26} />
              <h3>{t("landing.architecture.centralBackend")}</h3>
            </div>
            <p>FastAPI + PostgreSQL</p>
            <div className="backend-features">
              {list("landing.architecture.backendFeatures").map((item) => (
                <span key={item}>{item}</span>
              ))}
            </div>
          </div>
          <div
            className="service-rail"
            aria-label={t("landing.architecture.servicesAria")}
          >
            <IconCard
              icon={Sparkles}
              title={t("landing.architecture.aiServices")}
              label={t("landing.architecture.aiServicesLabel")}
              tone="amber"
            />
            <IconCard
              icon={Bell}
              title={t("landing.architecture.notifications")}
              label={t("landing.architecture.notificationsLabel")}
              tone="blue"
            />
            <IconCard
              icon={Cloud}
              title={t("landing.architecture.fileStorage")}
              label={t("landing.architecture.fileStorageLabel")}
            />
          </div>
          <FlowArrow vertical label={t("landing.architecture.sameData")} />
          <div className="architecture-interface">
            <div className="phone-mini">
              <div className="phone-speaker" />
              <div className="space-y-2 p-3 pt-5">
                <div className="h-5 w-2/3 rounded bg-primary/15" />
                <div className="h-14 rounded-lg bg-muted" />
                <div className="h-14 rounded-lg bg-muted" />
              </div>
            </div>
            <div>
              <span className="node-label">
                {t("landing.architecture.fieldInterface")}
              </span>
              <h3>{t("landing.architecture.mobileApplication")}</h3>
              <p>{t("landing.architecture.mobileFeatures")}</p>
            </div>
          </div>
        </div>
        <div className="architecture-note">
          <Network size={22} />
          <strong>{t("landing.architecture.noteStrong")}</strong>
          <span>{t("landing.architecture.noteText")}</span>
        </div>
      </div>
    </section>
  );
};

const ROLE_KEYS = [
  "owner",
  "projectManager",
  "contractorEngineer",
  "siteEngineer",
  "consultantEngineer",
  "administrator",
] as const;
const ROLE_ICONS: Record<(typeof ROLE_KEYS)[number], LucideIcon> = {
  owner: Building2,
  projectManager: BriefcaseBusiness,
  contractorEngineer: HardHat,
  siteEngineer: Smartphone,
  consultantEngineer: SearchCheck,
  administrator: UserCog,
};

const RolesSection = () => {
  const { t, list } = useCopy();
  return (
    <section id="roles" className="landing-section">
      <div className="landing-container">
        <SectionHeading
          eyebrow={t("landing.roles.eyebrow")}
          title={t("landing.roles.title")}
        />
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {ROLE_KEYS.map((key) => {
            const Icon = ROLE_ICONS[key];
            const mobile = key === "siteEngineer";
            return (
              <article
                key={key}
                className={`role-card ${mobile ? "role-card-highlight" : ""}`}
              >
                <div className="flex items-start justify-between">
                  <span className="role-icon">
                    <Icon size={21} />
                  </span>
                  {mobile && (
                    <span className="mobile-chip">
                      <Smartphone size={12} /> {t("landing.roles.mobileFirst")}
                    </span>
                  )}
                </div>
                <h3 className="mt-4 text-lg font-bold">
                  {t(`landing.roles.${key}.name`)}
                </h3>
                <p className="text-sm font-medium text-accent">
                  {t(`landing.roles.${key}.purpose`)}
                </p>
                <ul className="mt-4 space-y-2">
                  {list(`landing.roles.${key}.items`).map((item) => (
                    <li key={item}>
                      <Check size={14} />
                      {item}
                    </li>
                  ))}
                </ul>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
};

const TaskLifecycle = () => {
  const { t, list } = useCopy();
  const [outcome, setOutcome] = useState<"approved" | "rejected">("approved");
  const steps = list("landing.lifecycle.steps");
  const path = list(
    outcome === "approved"
      ? "landing.lifecycle.approvedSteps"
      : "landing.lifecycle.rejectedSteps",
  );
  return (
    <section
      id="workflow"
      className="landing-section landing-ink text-white scroll-mt-20"
    >
      <div className="landing-container">
        <SectionHeading
          eyebrow={t("landing.lifecycle.eyebrow")}
          title={t("landing.lifecycle.title")}
          description={t("landing.lifecycle.description")}
        />
        <div className="lifecycle-track">
          {steps.map((step, index) => (
            <div className="lifecycle-item" key={step}>
              <span>{String(index + 1).padStart(2, "0")}</span>
              <strong>{step}</strong>
              {index < steps.length - 1 && (
                <ArrowRight size={18} className="rtl-flip" />
              )}
            </div>
          ))}
        </div>
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          <button
            onClick={() => setOutcome("approved")}
            className={`outcome-button approved ${outcome === "approved" ? "active" : ""}`}
          >
            <CheckCircle2 size={17} /> {t("landing.lifecycle.approvedPath")}
          </button>
          <button
            onClick={() => setOutcome("rejected")}
            className={`outcome-button rejected ${outcome === "rejected" ? "active" : ""}`}
          >
            <XCircle size={17} /> {t("landing.lifecycle.rejectedPath")}
          </button>
        </div>
        <div className={`outcome-path ${outcome}`}>
          {path.map((step, i) => (
            <div className="outcome-step" key={step}>
              {outcome === "approved" ? (
                <CheckCircle2 size={19} />
              ) : (
                <RefreshCw size={18} />
              )}
              <span>{step}</span>
              {i < path.length - 1 && (
                <ArrowRight size={18} className="rtl-flip" />
              )}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};

const MobileFlow = () => {
  const { t, list } = useCopy();
  const [recording, setRecording] = useState(false);
  const actionIcons: LucideIcon[] = [
    ClipboardList,
    Gauge,
    Camera,
    TriangleAlert,
    FileText,
    Bell,
  ];
  return (
    <section
      id="mobile-ai"
      className="landing-section bg-muted/25 scroll-mt-20"
    >
      <div className="landing-container">
        <SectionHeading
          eyebrow={t("landing.mobile.eyebrow")}
          title={t("landing.mobile.title")}
          description={t("landing.mobile.description")}
        />
        <div className="grid items-center gap-12 lg:grid-cols-[0.72fr_1.28fr]">
          <div className="phone-mockup">
            <div className="phone-top">
              <span>9:41</span>
              <i />
            </div>
            <div className="px-5 pb-6">
              <p className="text-xs text-muted-foreground">
                {t("landing.mobile.projectName")}
              </p>
              <h3 className="mt-1 text-xl font-extrabold">
                {t("landing.mobile.greeting")}
              </h3>
              <div className="mt-5 grid grid-cols-2 gap-2">
                {list("landing.mobile.actions").map((label, i) => {
                  const C = actionIcons[i];
                  return (
                    <button className="mobile-action" key={label}>
                      <C size={17} />
                      {label}
                    </button>
                  );
                })}
              </div>
              <button
                className={`voice-button ${recording ? "recording" : ""}`}
                onClick={() => setRecording(!recording)}
              >
                <Mic2 size={26} />
                <span>
                  {recording
                    ? t("landing.mobile.recording")
                    : t("landing.mobile.voiceUpdate")}
                </span>
              </button>
            </div>
          </div>
          <div>
            <div className="voice-quote">
              <Mic2 size={22} />
              <p>{t("landing.mobile.quote")}</p>
            </div>
            <div className="ai-pipeline">
              {list("landing.mobile.pipeline").map((item, i, all) => (
                <div key={item}>
                  <span>{i + 1}</span>
                  {item}
                  {i < all.length - 1 && (
                    <ChevronRight size={16} className="rtl-flip" />
                  )}
                </div>
              ))}
            </div>
            <div className="extraction-grid">
              <span>
                <small>{t("landing.mobile.fieldTask")}</small>
                {t("landing.mobile.taskValue")}
              </span>
              <span>
                <small>{t("landing.mobile.fieldProgress")}</small>
                {t("landing.mobile.progressValue")}
              </span>
              <span>
                <small>{t("landing.mobile.fieldCost")}</small>
                {t("landing.mobile.costValue")}
              </span>
              <span>
                <small>{t("landing.mobile.fieldNext")}</small>
                {t("landing.mobile.nextValue")}
              </span>
            </div>
            <div className="validation-flow">
              <span>
                <Sparkles size={17} /> {t("landing.mobile.aiSuggestion")}
              </span>
              <ArrowRight size={16} className="rtl-flip" />
              <span>
                <ShieldCheck size={17} /> {t("landing.mobile.ruleValidation")}
              </span>
              <ArrowRight size={16} className="rtl-flip" />
              <span>
                <KeyRound size={17} /> {t("landing.mobile.authorizedAction")}
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};

const AILayer = () => {
  const { t } = useCopy();
  const modules = [
    { icon: Mic2, key: "voice" },
    { icon: SearchCheck, key: "askProject" },
    { icon: Bot, key: "agents" },
    { icon: Layers3, key: "ifcChecks" },
  ] as const;
  return (
    <section id="ai" className="landing-section scroll-mt-20">
      <div className="landing-container">
        <SectionHeading
          eyebrow={t("landing.ai.eyebrow")}
          title={t("landing.ai.title")}
          description={t("landing.ai.description")}
        />
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {modules.map(({ icon, key }) => (
            <IconCard
              key={key}
              icon={icon}
              title={t(`landing.ai.${key}.title`)}
              tone="amber"
            >
              <p className="mt-3 text-sm leading-relaxed text-muted-foreground">
                {t(`landing.ai.${key}.text`)}
              </p>
            </IconCard>
          ))}
        </div>
        <p className="statement-line">
          <ShieldCheck size={20} />
          <strong>{t("landing.ai.statementStrong")}</strong>{" "}
          {t("landing.ai.statementRest")}
        </p>
      </div>
    </section>
  );
};

const ProblemValue = () => {
  const { t, list } = useCopy();
  return (
    <section id="why" className="landing-section scroll-mt-20">
      <div className="landing-container">
        <SectionHeading
          eyebrow={t("landing.problem.eyebrow")}
          title={t("landing.problem.title")}
          description={t("landing.problem.description")}
        />
        <div className="problem-split">
          <article className="problem-col scattered">
            <div className="section-kicker">{t("landing.problem.today")}</div>
            <h3 className="mt-2 text-xl font-extrabold">
              {t("landing.problem.scattered")}
            </h3>
            <ul>
              {list("landing.problem.scatteredItems").map((item) => (
                <li key={item}>
                  <XCircle size={15} />
                  {item}
                </li>
              ))}
            </ul>
          </article>
          <div className="comparison-middle">
            <ArrowRight size={22} className="rtl-flip" />
            <span>{t("landing.problem.oneWorkspace")}</span>
          </div>
          <article className="problem-col connected">
            <div className="section-kicker">
              {t("landing.problem.withPlatform")}
            </div>
            <h3 className="mt-2 text-xl font-extrabold">
              {t("landing.problem.connected")}
            </h3>
            <ul>
              {list("landing.problem.connectedItems").map((item) => (
                <li key={item}>
                  <Check size={15} />
                  {item}
                </li>
              ))}
            </ul>
          </article>
        </div>
      </div>
    </section>
  );
};

const FEATURE_KEYS = [
  "projectsTasks",
  "scheduling",
  "siteReports",
  "fieldEvidence",
  "costs",
  "communication",
  "ownerRequests",
  "documents",
  "ifc",
  "issues",
  "reminders",
  "bilingual",
] as const;
const FEATURE_ICONS: LucideIcon[] = [
  ClipboardList,
  CalendarClock,
  FileText,
  Camera,
  Banknote,
  MessageSquareText,
  CircleUserRound,
  FolderSearch,
  Building2,
  TriangleAlert,
  Bell,
  Languages,
];

const CoreFeatures = () => {
  const { t } = useCopy();
  return (
    <section id="features" className="landing-section bg-muted/25 scroll-mt-20">
      <div className="landing-container">
        <SectionHeading
          eyebrow={t("landing.features.eyebrow")}
          title={t("landing.features.title")}
          description={t("landing.features.description")}
        />
        <div className="feature-grid">
          {FEATURE_KEYS.map((key, i) => (
            <IconCard
              key={key}
              icon={FEATURE_ICONS[i]}
              title={t(`landing.features.${key}.title`)}
            >
              <p>{t(`landing.features.${key}.body`)}</p>
            </IconCard>
          ))}
        </div>
      </div>
    </section>
  );
};

const ACCOUNTABILITY_KEYS = [
  "audit",
  "accessByRole",
  "reviewChains",
  "noSelfApproval",
  "humanAuthority",
  "traceable",
] as const;
const ACCOUNTABILITY_ICONS: LucideIcon[] = [
  Activity,
  LockKeyhole,
  FileCheck2,
  ShieldCheck,
  UserCog,
  Workflow,
];

const AccountabilitySection = () => {
  const { t } = useCopy();
  return (
    <section
      id="accountability"
      className="landing-section bg-muted/25 scroll-mt-20"
    >
      <div className="landing-container">
        <SectionHeading
          eyebrow={t("landing.accountability.eyebrow")}
          title={t("landing.accountability.title")}
          description={t("landing.accountability.description")}
        />
        <div className="accountability-grid">
          {ACCOUNTABILITY_KEYS.map((key, i) => {
            const Icon = ACCOUNTABILITY_ICONS[i];
            return (
              <div key={key}>
                <Icon size={19} />
                <strong className="mt-3">
                  {t(`landing.accountability.${key}.title`)}
                </strong>
                <p>{t(`landing.accountability.${key}.body`)}</p>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
};

export const LandingPage = () => {
  const { t, list } = useCopy();
  const finalFlow = list("landing.final.flow");
  return (
    <div className="landing-page">
      <section className="hero-section">
        <div className="blueprint-grid" />
        <div className="landing-container relative">
          <div className="hero-copy">
            <div className="mb-7 flex justify-center">
              <ConstrixLogo variant="full" size={46} inverted />
            </div>
            <div className="section-kicker">
              <HardHat size={15} /> {t("landing.hero.kicker")}
            </div>
            <h1>
              {t("landing.hero.titleLine1")}
              <br />
              <span>{t("landing.hero.titleLine2")}</span>
            </h1>
            <p>{t("landing.hero.description")}</p>
            <div className="hero-actions">
              <Link to={ROUTES.LOGIN} className="primary-cta">
                {t("landing.hero.openPlatform")}{" "}
                <ArrowRight size={17} className="rtl-flip" />
              </Link>
              <a href="#features" className="secondary-cta">
                {t("landing.hero.seeHow")} <ArrowDown size={17} />
              </a>
            </div>
          </div>
          <div className="hero-scene" aria-label={t("landing.hero.sceneAria")}>
            <div className="hero-panel">
              <h4>{t("landing.hero.floorPlan")}</h4>
              <div className="hero-plan" aria-hidden="true">
                <i />
                <i />
                <i />
                <b>{t("landing.hero.groundFloor")}</b>
              </div>
            </div>
            <div className="hero-stack">
              <div className="hero-panel">
                <h4>{t("landing.hero.verifiedProgress")}</h4>
                <div className="hero-progress">
                  {list("landing.hero.progressItems").map((label, i) => {
                    const width = [100, 62, 18][i];
                    return (
                      <div key={label}>
                        <span>{label}</span>
                        <span>{width}%</span>
                        <u>
                          <b style={{ width: `${width}%` }} />
                        </u>
                      </div>
                    );
                  })}
                </div>
              </div>
              <div className="hero-panel">
                <h4>{t("landing.hero.latestFromSite")}</h4>
                <div className="mt-3 grid gap-2">
                  <div className="hero-evidence">
                    <Camera size={15} />
                    <span>{t("landing.hero.evidencePhotos")}</span>
                  </div>
                  <div className="hero-evidence">
                    <FileCheck2 size={15} />
                    <span>{t("landing.hero.evidenceReport")}</span>
                  </div>
                  <div className="hero-evidence">
                    <TriangleAlert size={15} />
                    <span>{t("landing.hero.evidenceIssue")}</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
          <div className="hero-proof">
            <span>
              <ShieldCheck size={17} /> {t("landing.hero.proofApprovals")}
            </span>
            <span>
              <Camera size={17} /> {t("landing.hero.proofEvidence")}
            </span>
            <span>
              <Workflow size={17} /> {t("landing.hero.proofDecisions")}
            </span>
            <span>
              <Smartphone size={17} /> {t("landing.hero.proofMobile")}
            </span>
          </div>
        </div>
      </section>
      <ProblemValue />
      <CoreFeatures />
      <TaskLifecycle />
      <MobileFlow />
      <AILayer />
      <RolesSection />
      <AccountabilitySection />
      <ArchitectureDiagram />
      <section className="final-section">
        <div className="landing-container text-center">
          <div className="section-kicker">{t("landing.final.kicker")}</div>
          <h2>
            {t("landing.final.titleLine1")}
            <br />
            {t("landing.final.titleLine2")}
          </h2>
          <div className="final-flow">
            {finalFlow.map((x, i) => (
              <span key={x}>
                {x}
                {i < finalFlow.length - 1 && (
                  <ArrowRight size={17} className="rtl-flip" />
                )}
              </span>
            ))}
          </div>
          <p>{t("landing.final.audience")}</p>
          <div className="hero-actions">
            <Link to={ROUTES.LOGIN} className="primary-cta">
              {t("landing.hero.openPlatform")}{" "}
              <ArrowRight size={17} className="rtl-flip" />
            </Link>
            <a href="#workflow" className="secondary-cta">
              {t("landing.final.seeModules")} <ArrowDown size={17} />
            </a>
          </div>
        </div>
      </section>
    </div>
  );
};
