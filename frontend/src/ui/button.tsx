import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/cn";
import { Kbd, Tooltip } from "./overlay";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-action text-action-ink hover:bg-action-hover",
  secondary: "border border-line bg-panel text-ink hover:border-edge",
  ghost: "text-ink hover:bg-ink/[0.07]",
  danger: "border border-over/50 bg-panel text-over hover:bg-over-soft",
};
const SIZES: Record<Size, string> = {
  sm: "h-8 gap-1.5 px-3.5 text-sm",
  md: "h-10 gap-2 px-5 text-base max-sm:px-3.5",
  lg: "h-12 gap-2 px-7 text-md",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  icon?: ReactNode;
}

export const buttonClass = (variant: Variant = "secondary", size: Size = "md", className?: string) =>
  cn(
    "inline-flex shrink-0 select-none items-center justify-center whitespace-nowrap rounded-full font-medium transition-colors",
    "disabled:pointer-events-none disabled:opacity-45",
    VARIANTS[variant],
    SIZES[size],
    className,
  );

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "secondary", size = "md", loading, icon, children, className, disabled, type = "button", ...props },
  ref,
) {
  return (
    <button ref={ref} type={type} disabled={disabled || loading} aria-busy={loading || undefined} className={buttonClass(variant, size, className)} {...props}>
      {loading ? <Loader2 className="size-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
});

interface IconButtonProps extends Omit<ButtonProps, "children" | "icon"> {
  label: string;
  shortcut?: string;
  children: ReactNode;
}

/** Icon only, so it always has a name and a tooltip. */
export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton(
  { label, shortcut, children, size = "md", variant = "ghost", className, loading, ...props },
  ref,
) {
  return (
    <Tooltip content={<>{label}{shortcut && <Kbd className="ml-2">{shortcut}</Kbd>}</>}>
      <Button ref={ref} aria-label={label} size={size} variant={variant} loading={loading}
        className={cn("p-0 max-sm:px-0 [&_svg]:size-[18px] [&_svg]:stroke-[1.6]", { sm: "size-8", md: "size-10", lg: "size-12" }[size], className)} {...props}>
        {loading ? null : children}
      </Button>
    </Tooltip>
  );
});
