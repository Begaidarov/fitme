import * as React from "react";

import { cn } from "@/lib/utils";

const fieldBase =
  "w-full border border-input bg-field px-5 text-base text-foreground transition-colors duration-150 hover:border-[#9e9e9e] focus-visible:border-foreground aria-[invalid=true]:border-foreground aria-[invalid=true]:border-[1.5px]";

/** One-line field: 48px pill on #FAFAFA. */
export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => (
    <input ref={ref} className={cn(fieldBase, "h-12 rounded-full", className)} {...props} />
  ),
);
Input.displayName = "Input";

/** Multi-line field: square corners. */
export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => (
  <textarea
    ref={ref}
    className={cn(fieldBase, "min-h-28 resize-y rounded-none py-3.5 leading-normal", className)}
    {...props}
  />
));
Textarea.displayName = "Textarea";

export const Select = React.forwardRef<
  HTMLSelectElement,
  React.SelectHTMLAttributes<HTMLSelectElement>
>(({ className, ...props }, ref) => (
  <select ref={ref} className={cn(fieldBase, "h-12 rounded-full pr-9 text-sm", className)} {...props} />
));
Select.displayName = "Select";

/** Mono uppercase label above a field ("РОСТ, СМ"). */
export function Label({
  className,
  ...props
}: React.LabelHTMLAttributes<HTMLLabelElement>) {
  return <label className={cn("mono-label mb-2.5 block", className)} {...props} />;
}

export function FieldHint({ className, ...props }: React.HTMLAttributes<HTMLParagraphElement>) {
  return <p className={cn("mt-2 text-[13px] leading-normal text-muted-foreground", className)} {...props} />;
}

export function FieldError({ message, id }: { message?: string; id?: string }) {
  if (!message) return null;
  return (
    <p id={id} role="alert" className="mt-2 flex items-start gap-1.5 text-[13px] font-medium text-foreground">
      <span aria-hidden="true" className="mt-[3px] size-2.5 shrink-0 bg-foreground" />
      {message}
    </p>
  );
}
