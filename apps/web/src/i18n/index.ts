import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import fr from "./fr.json";

// French only for the MVP; all UI text lives in fr.json (Arabic can be added as another resource).
void i18n.use(initReactI18next).init({
  lng: "fr",
  fallbackLng: "fr",
  resources: { fr: { translation: fr } },
  interpolation: { escapeValue: false },
});

export default i18n;
