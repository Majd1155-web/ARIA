import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "@/lib/utils"

const badgeVariants = cva(
  "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium transition-colors",
  {
    variants: {
      variant: {
        default:     "bg-orange-500/15 text-orange-400 border border-orange-500/25",
        secondary:   "bg-white/8 text-white/60 border border-white/12",
        destructive: "bg-red-500/15 text-red-400 border border-red-500/25",
        success:     "bg-green-500/15 text-green-400 border border-green-500/25",
        outline:     "border border-white/15 text-white/60",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
)

export interface BadgeProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <div className={cn(badgeVariants({ variant }), className)} {...props} />
  )
}

export { Badge, badgeVariants }