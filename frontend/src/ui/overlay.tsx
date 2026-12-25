import type { ComponentProps, ReactNode } from "react";
import * as D from "@radix-ui/react-dialog";
import * as M from "@radix-ui/react-dropdown-menu";
import * as P from "@radix-ui/react-popover";
import * as T from "@radix-ui/react-tooltip";
import { Check, X } from "lucide-react";
import { cn } from "@/lib/cn";

const SURFACE = "z-50 rounded-md border border-line bg-panel text-ink shadow-pop";
const POP = "data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 duration-100";

export function Kbd({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <kbd className={cn("inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-sm border border-current/25 px-1 font-sans text-[11px] font-medium leading-none opacity-80", className)}>
      {children}
    </kbd>
  );
}

export const TooltipProvider = ({ children }: { children: ReactNode }) => <T.Provider delayDuration={350}>{children}</T.Provider>;

export function Tooltip({ content, children, side }: { content: ReactNode; children: ReactNode; side?: "top" | "right" | "bottom" | "left" }) {
  if (!content) return children;
  return (
    <T.Root>
      <T.Trigger asChild>{children}</T.Trigger>
      <T.Portal>
        <T.Content side={side} sideOffset={6} collisionPadding={8} className="z-[60] max-w-72 rounded bg-ink px-2 py-1 text-xs text-ground animate-in fade-in-0">
          {content}
        </T.Content>
      </T.Portal>
    </T.Root>
  );
}

interface DialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  size?: "sm" | "md" | "lg" | "xl";
}

/** A dialog in the middle of the screen; on a phone it rises from the bottom edge. */
export function Dialog({ open, onOpenChange, title, description, children, footer, size = "md" }: DialogProps) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className={cn("fixed inset-0 z-50 bg-[#0a1a2a]/45", POP)} />
        <D.Content
          {...(description ? {} : { "aria-describedby": undefined })}
          className={cn(
            SURFACE, POP, "fixed inset-x-0 bottom-0 flex max-h-[92dvh] flex-col rounded-b-none",
            "md:inset-x-auto md:bottom-auto md:left-1/2 md:top-[8vh] md:max-h-[84vh] md:w-[calc(100vw-3rem)] md:-translate-x-1/2 md:rounded-md",
            { sm: "md:max-w-md", md: "md:max-w-xl", lg: "md:max-w-3xl", xl: "md:max-w-5xl" }[size],
          )}
        >
          <header className="flex items-start gap-4 border-b border-line px-5 py-3.5">
            <div className="min-w-0 flex-1">
              <D.Title className="text-xl">{title}</D.Title>
              {description && <D.Description className="mt-0.5 text-sm text-muted">{description}</D.Description>}
            </div>
            <D.Close className="-mr-2 grid size-9 shrink-0 place-items-center rounded text-muted hover:bg-ink/[0.07] hover:text-ink" aria-label="Close">
              <X className="size-[18px]" />
            </D.Close>
          </header>
          <div className="scroll-thin min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
          {footer && <footer className="flex flex-wrap items-center justify-end gap-2 border-t border-line px-5 py-3">{footer}</footer>}
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}

/** A panel that slides in from the right, for detail that should not lose the page behind it. */
export function Drawer({ open, onOpenChange, title, children, footer }: Omit<DialogProps, "size" | "description">) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className={cn("fixed inset-0 z-50 bg-[#0a1a2a]/45", POP)} />
        <D.Content aria-describedby={undefined} className={cn("fixed inset-y-0 right-0 z-50 flex w-full max-w-md flex-col border-l border-line bg-panel shadow-pop duration-150 data-[state=open]:animate-in data-[state=open]:slide-in-from-right data-[state=closed]:animate-out data-[state=closed]:slide-out-to-right")}>
          <header className="flex items-center gap-4 border-b border-line px-5 py-3">
            <D.Title className="min-w-0 flex-1 truncate text-xl">{title}</D.Title>
            <D.Close className="-mr-2 grid size-9 place-items-center rounded text-muted hover:bg-ink/[0.07] hover:text-ink" aria-label="Close"><X className="size-[18px]" /></D.Close>
          </header>
          <div className="scroll-thin min-h-0 flex-1 overflow-y-auto p-5">{children}</div>
          {footer && <footer className="flex justify-end gap-2 border-t border-line px-5 py-3">{footer}</footer>}
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}

export function Menu({ trigger, children, align = "end" }: { trigger: ReactNode; children: ReactNode; align?: "start" | "end" }) {
  return (
    <M.Root>
      <M.Trigger asChild>{trigger}</M.Trigger>
      <M.Portal>
        <M.Content align={align} sideOffset={4} collisionPadding={8} className={cn(SURFACE, POP, "scroll-thin max-h-[60vh] min-w-48 overflow-y-auto p-1")}>
          {children}
        </M.Content>
      </M.Portal>
    </M.Root>
  );
}

export function MenuItem({ icon, children, shortcut, checked, danger, className, ...props }: ComponentProps<typeof M.Item> & { icon?: ReactNode; shortcut?: string; checked?: boolean; danger?: boolean }) {
  return (
    <M.Item className={cn("flex min-h-8 cursor-default select-none items-center gap-2.5 rounded-sm px-2 py-1 text-base outline-none data-[disabled]:opacity-45 data-[highlighted]:bg-action-soft [&_svg]:size-4 [&_svg]:shrink-0", danger && "text-over", className)} {...props}>
      {icon}
      <span className="min-w-0 flex-1 truncate">{children}</span>
      {checked && <Check className="text-action" aria-label="Selected" />}
      {shortcut && <Kbd>{shortcut}</Kbd>}
    </M.Item>
  );
}

export const MenuLabel = ({ children }: { children: ReactNode }) => <M.Label className="px-2 pb-1 pt-2 text-xs text-muted">{children}</M.Label>;
export const MenuSeparator = () => <M.Separator className="my-1 h-px bg-line" />;

export function Popover({ trigger, children, align = "start", className, open, onOpenChange }: { trigger: ReactNode; children: ReactNode; align?: "start" | "center" | "end"; className?: string; open?: boolean; onOpenChange?: (open: boolean) => void }) {
  return (
    <P.Root open={open} onOpenChange={onOpenChange}>
      <P.Trigger asChild>{trigger}</P.Trigger>
      <P.Portal>
        <P.Content align={align} sideOffset={4} collisionPadding={8} className={cn(SURFACE, POP, "w-72 p-3", className)}>{children}</P.Content>
      </P.Portal>
    </P.Root>
  );
}
