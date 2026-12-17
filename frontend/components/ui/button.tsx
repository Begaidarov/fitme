import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";

import { cn } from "@/lib/utils";

/** Pills: black (main), outline (second), ghost (quiet). 48px tall, uppercase 14px. */
const buttonVariants = cva(
  "inline-flex cursor-pointer items-center justify-center gap-2.5 whitespace-nowrap rounded-full font-medium uppercase tracking-[0.02em] transition-colors duration-150 disabled:pointer-events-none disabled:opacity-40 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary: "bg-foreground text-white hover:bg-primary-hover",
        dark: "bg-foreground text-white hover:bg-primary-hover",
        outline: "border border-foreground bg-transparent text-foreground hover:bg-foreground hover:text-white",
        ghost: "border border-input bg-white text-foreground hover:border-foreground",
        link: "h-auto px-0 normal-case tracking-normal text-foreground underline underline-offset-4 hover:no-underline",
      },
      size: {
        lg: "h-12 px-6 text-sm",
        md: "h-11 px-5 text-sm",
        sm: "h-11 px-4 text-[13px]",
        icon: "size-11 p-0",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return <Comp ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />;
  },
);
Button.displayName = "Button";

/** The ↗ arrow at the end of main buttons and "( Смотреть )" links. */
export function ArrowUpRight({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.4"
      strokeLinecap="square"
      aria-hidden="true"
      className={cn("size-4", className)}
    >
      <path d="M4.5 11.5 11.5 4.5M5.5 4.5h6v6" />
    </svg>
  );
}

export { buttonVariants };
