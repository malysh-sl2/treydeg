/** Persistent banner required by spec section 48. */

export function VirtualBanner() {
  return (
    <div className="virtual-banner" role="alert" data-testid="virtual-banner">
      Віртуальна торгівля — реальні кошти не використовуються
    </div>
  );
}
