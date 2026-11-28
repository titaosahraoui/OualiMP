import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import logo from "../assets/ouali-logo-fond-blanc.jpg";
import { formatDateTime } from "../format";
import type { Copy } from "./usePrintCopies";
import "./print.css";

/** The branded A5 sheet every printed document uses: header, copy badge, body, footer. The body is
 * rendered once per copy (see `usePrintCopies`); each copy after the first starts on a new page. */
export function PrintDocument({
  companyName,
  title,
  number,
  at,
  cancelled = false,
  cancelledLabel,
  copies,
  children,
}: {
  companyName: string;
  title: string;
  number: string;
  at: string;
  cancelled?: boolean;
  cancelledLabel?: string;
  copies: Copy[];
  children: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <>
      {copies.map((copy) => (
        <section className="print-doc" data-copy={copy} key={copy}>
          {cancelled && <div className="print-cancelled">{cancelledLabel}</div>}
          <div className="print-badge">{copy === "client" ? t("print.copyClient") : t("print.copyArchive")}</div>
          <header className="print-head">
            <img className="print-logo" src={logo} alt="" />
            <div className="print-company">{companyName}</div>
            <div className="print-title">
              <div className="print-title-name">{title}</div>
              <div className="print-title-number">{number}</div>
              <div className="print-muted">{formatDateTime(at)}</div>
            </div>
          </header>
          <div className="print-body">{children}</div>
          <footer className="print-foot">
            <span>{`${companyName} · ${number}`}</span>
          </footer>
        </section>
      ))}
    </>
  );
}
