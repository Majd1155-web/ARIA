"use client"

import * as TooltipPrimitive from "@radix-ui/react-tooltip"
import { cn } from "@/lib/utils"

const TooltipProvider = TooltipPrimitive.Provider
const Tooltip         = TooltipPrimitive.Root
const TooltipTrigger  = TooltipPrimitive.Trigger

interface TooltipContentProps {
  className?:   string
  sideOffset?:  number
  children?:    React.ReactNode
  side?:        "top" | "right" | "bottom" | "left"
  align?:       "start" | "center" | "end"
}

function TooltipContent({
  className,
  sideOffset = 6,
  ...props
}: TooltipContentProps) {
  return (
    <TooltipPrimitive.Portal>
      <TooltipPrimitive.Content
        sideOffset={sideOffset}
        className={cn(
          "z-50 overflow-hidden rounded-xl",
          "bg-[#1a1a2e] border border-white/10",
          "px-3 py-1.5 text-xs text-white/80",
          "shadow-[0_8px_32px_#00000060]",
          "animate-in fade-in-0 zoom-in-95",
          "data-[state=closed]:animate-out data-[state=closed]:fade-out-0",
          "data-[side=bottom]:slide-in-from-top-2",
          "data-[side=top]:slide-in-from-bottom-2",
          className
        )}
        {...props}
      />
    </TooltipPrimitive.Portal>
  )
}

export { Tooltip, TooltipTrigger, TooltipContent, TooltipProvider }