import JsBarcode from "jsbarcode";
import { useEffect, useRef } from "react";

export function Barcode({ value }: { value: string }) {
  const ref = useRef<SVGSVGElement | null>(null);

  useEffect(() => {
    if (ref.current && value) {
      try {
        JsBarcode(ref.current, value, {
          format: "CODE128",
          displayValue: false,
          margin: 0,
          height: 40,
        });
      } catch {
        // ignored if rendering fails
      }
    }
  }, [value]);

  return <svg ref={ref} className="barcode" />;
}
