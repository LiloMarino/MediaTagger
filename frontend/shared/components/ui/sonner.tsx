'use client'

import { Toaster as Sonner, type ToasterProps } from 'sonner'

// Os avisos curtos do app, com as cores do design system; o `<Toaster>` é montado uma vez no layout.
function Toaster(props: ToasterProps) {
  return (
    <Sonner
      theme="light"
      position="bottom-center"
      className="toaster group"
      toastOptions={{
        classNames: {
          toast: 'font-sans! text-sm!',
          actionButton: 'bg-primary! text-primary-foreground! hover:bg-primary/80!',
          cancelButton: 'bg-secondary! text-secondary-foreground!',
        },
      }}
      style={
        {
          '--normal-bg': 'var(--popover)',
          '--normal-text': 'var(--popover-foreground)',
          '--normal-border': 'var(--border)',
          '--success-bg': 'var(--success-tint)',
          '--success-text': 'var(--success)',
          '--success-border': 'var(--success-tint)',
          '--error-bg': 'var(--background)',
          '--error-text': 'var(--destructive)',
          '--error-border': 'var(--destructive)',
          '--border-radius': 'var(--radius)',
        } as React.CSSProperties
      }
      {...props}
    />
  )
}

export { Toaster }
