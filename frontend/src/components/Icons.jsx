import {
  AlertTriangle,
  ArrowLeftRight,
  BarChart3,
  Calculator,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Clock,
  Crosshair,
  Filter,
  Home,
  Info,
  Layers,
  LayoutGrid,
  MapPin,
  Menu,
  Monitor,
  RefreshCw,
  Scale,
  Search,
  ShieldCheck,
  Smartphone,
  Table,
  TrendingDown,
  TrendingUp,
  X,
} from "lucide-react";

const baseProps = {
  strokeWidth: 1.5,
  "aria-hidden": "true",
  focusable: "false",
};

export function BrandMark({ size = 28, className = "" }) {
  const base =
    typeof import.meta !== "undefined" && import.meta.env?.BASE_URL
      ? import.meta.env.BASE_URL
      : "/";
  const normalizedBase = base.endsWith("/") ? base : `${base}/`;
  return (
    <img
      src={`${normalizedBase}pwa-icon-192.png`}
      alt=""
      width={size}
      height={size}
      className={`brand-logo-img ${className}`.trim()}
      aria-hidden="true"
    />
  );
}

export function HomeIcon({ size = 16, className = "" }) {
  return <Home size={size} className={className} {...baseProps} />;
}

export function TableIcon({ size = 16, className = "" }) {
  return <Table size={size} className={className} {...baseProps} />;
}

export function CompareIcon({ size = 16, className = "" }) {
  return <ArrowLeftRight size={size} className={className} {...baseProps} />;
}

export function CalculatorIcon({ size = 16, className = "" }) {
  return <Calculator size={size} className={className} {...baseProps} />;
}

export function MapPinIcon({ size = 16, className = "" }) {
  return <MapPin size={size} className={className} {...baseProps} />;
}

export function BarChartIcon({ size = 16, className = "" }) {
  return <BarChart3 size={size} className={className} {...baseProps} />;
}

export function LayersIcon({ size = 16, className = "" }) {
  return <Layers size={size} className={className} {...baseProps} />;
}

export function GridIcon({ size = 16, className = "" }) {
  return <LayoutGrid size={size} className={className} {...baseProps} />;
}

export function TrendUpIcon({ size = 16, className = "" }) {
  return <TrendingUp size={size} className={className} {...baseProps} />;
}

export function TrendDownIcon({ size = 16, className = "" }) {
  return <TrendingDown size={size} className={className} {...baseProps} />;
}

export function ShieldCheckIcon({ size = 16, className = "" }) {
  return <ShieldCheck size={size} className={className} {...baseProps} />;
}

export function AlertTriangleIcon({ size = 16, className = "" }) {
  return <AlertTriangle size={size} className={className} {...baseProps} />;
}

export function InfoIcon({ size = 16, className = "" }) {
  return <Info size={size} className={className} {...baseProps} />;
}

export function ClockIcon({ size = 16, className = "" }) {
  return <Clock size={size} className={className} {...baseProps} />;
}

export function SearchIcon({ size = 16, className = "" }) {
  return <Search size={size} className={className} {...baseProps} />;
}

export function FilterIcon({ size = 16, className = "" }) {
  return <Filter size={size} className={className} {...baseProps} />;
}

export function RefreshIcon({ size = 16, className = "" }) {
  return <RefreshCw size={size} className={className} {...baseProps} />;
}

export function CrosshairIcon({ size = 16, className = "" }) {
  return <Crosshair size={size} className={className} {...baseProps} />;
}

export function ChevronUpIcon({ size = 16, className = "" }) {
  return <ChevronUp size={size} className={className} {...baseProps} />;
}

export function ChevronDownIcon({ size = 16, className = "" }) {
  return <ChevronDown size={size} className={className} {...baseProps} />;
}

export function ChevronLeftIcon({ size = 16, className = "" }) {
  return <ChevronLeft size={size} className={className} {...baseProps} />;
}

export function ChevronRightIcon({ size = 16, className = "" }) {
  return <ChevronRight size={size} className={className} {...baseProps} />;
}

export function MenuIcon({ size = 18, className = "" }) {
  return <Menu size={size} className={className} {...baseProps} />;
}

export function CloseIcon({ size = 16, className = "" }) {
  return <X size={size} className={className} {...baseProps} />;
}

export function SmartphoneIcon({ size = 16, className = "" }) {
  return <Smartphone size={size} className={className} {...baseProps} />;
}

export function MonitorIcon({ size = 16, className = "" }) {
  return <Monitor size={size} className={className} {...baseProps} />;
}
