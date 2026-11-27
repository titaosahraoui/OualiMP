import { UnstyledButton } from "@mantine/core";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { IconDots } from "../icons";
import { ApprovalsBadge } from "./ApprovalsBadge";
import type { Tab } from "./nav";
import { useKeyboardOpen } from "./useKeyboardOpen";
import { useViewTransition } from "./useViewTransition";

type Props = { tabs: Tab[]; activeTo: string | undefined; onMore: () => void };

/** The phone's bottom tab bar, iOS style: an icon over a small label, the open page in the primary colour. */
export function TabBar({ tabs, activeTo, onMore }: Props) {
  const { t } = useTranslation();
  const keyboardOpen = useKeyboardOpen();
  const { go } = useViewTransition();
  return (
    <nav className="tabbar" data-hidden={keyboardOpen ? "true" : undefined} aria-label={t("shell.tabs")}>
      {tabs.map((tab) => {
        if (tab === "more") {
          return (
            <UnstyledButton key="more" className="tabbar-tab" onClick={onMore} aria-label={t("shell.more")}>
              <IconDots size={24} stroke={1.6} aria-hidden />
              <span className="tabbar-label">{t("shell.more")}</span>
            </UnstyledButton>
          );
        }
        const active = tab.to === activeTo;
        return (
          <Link
            key={tab.to}
            to={tab.to}
            className="tabbar-tab"
            aria-current={active ? "page" : undefined}
            onClick={(e) => {
              if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
              e.preventDefault();
              go(tab.to);
            }}
          >
            <span className="tabbar-icon">
              <tab.icon size={24} stroke={1.6} aria-hidden />
              {tab.badge === "approvals" && (
                <span className="tabbar-badge">
                  <ApprovalsBadge />
                </span>
              )}
            </span>
            <span className="tabbar-label">{t(tab.label)}</span>
          </Link>
        );
      })}
    </nav>
  );
}
