import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"
import { Slot } from "radix-ui"
import { cn } from "@/lib/utils"

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-xl text-sm font-medium transition-all duration-200 outline-none disabled:pointer-events-none disabled:opacity-40 [&_svg]:pointer-events-none [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        // primary — orange brand button
        default: `
          bg-gradient-to-b from-orange-500/25 to-orange-600/15
          border border-orange-500/35 hover:border-orange-500/60
          text-orange-300 hover:text-orange-200
          shadow-[0_0_16px_#d87c2a20] hover:shadow-[0_0_24px_#d87c2a35]
          hover:from-orange-500/35 hover:to-orange-600/25
        `,
        // ghost — transparent with subtle hover
        ghost: `
          text-white/50 hover:text-white/80
          hover:bg-white/6 border border-transparent
          hover:border-white/10
        `,
        // destructive — red for dangerous actions
        destructive: `
          bg-red-500/10 border border-red-500/20
          text-red-400 hover:text-red-300
          hover:bg-red-500/20 hover:border-red-500/35
        `,
        // outline — bordered, no fill
        outline: `
          border border-white/12 hover:border-white/20
          text-white/60 hover:text-white/90
          hover:bg-white/4
        `,
        // success — green
        success: `
          bg-green-500/10 border border-green-500/20
          text-green-400 hover:text-green-300
          hover:bg-green-500/20
        `,
      },
      size: {
        sm:      "h-8  px-3 text-xs",
        default: "h-10 px-4 text-sm",
        lg:      "h-12 px-6 text-base",
        icon:    "h-9 w-9 p-0",
      },
    },
    defaultVariants: {
      variant: "default",
      size:    "default",
    },
  }
)

function Button({
  className,
  variant,
  size,
  asChild = false,
  ...props
}: React.ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & {
    asChild?: boolean
  }) {
  const Comp = asChild ? Slot.Root : "button"
  return (
    <Comp
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
}

export { Button, buttonVariants }