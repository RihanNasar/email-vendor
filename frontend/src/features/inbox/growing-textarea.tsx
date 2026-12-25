import { forwardRef, useImperativeHandle, useLayoutEffect, useRef, type TextareaHTMLAttributes } from "react";
import { cn } from "@/lib/cn";
import { Textarea } from "@/ui";

/** Grows with its text, up to maxHeight, so there is one scrollbar instead of two. */
export const GrowingTextarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement> & { minRows?: number; maxHeight?: string }>(
  function GrowingTextarea({ className, minRows = 3, maxHeight, value, style, ...props }, ref) {
    const box = useRef<HTMLTextAreaElement>(null);
    useImperativeHandle(ref, () => box.current!);
    useLayoutEffect(() => {
      const el = box.current;
      if (!el) return;
      el.style.height = "auto";
      el.style.height = `${el.scrollHeight + 2}px`;
    }, [value]);
    return <Textarea ref={box} rows={minRows} value={value} style={{ maxHeight, ...style }} className={cn("resize-none", className)} {...props} />;
  },
);
