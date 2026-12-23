; Sharp installer on high-DPI displays (user report 2026-12-23:
; "quality is pixelated during install"). Without DPI awareness Windows
; bitmap-stretches the whole wizard - blurry text and banner. NSIS 3
; ManifestDPIAware keeps every page pixel-sharp at native resolution.
; electron-builder includes this file automatically as build/installer.nsh.
ManifestDPIAware true
