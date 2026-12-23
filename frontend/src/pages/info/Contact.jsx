import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Mail } from "lucide-react";
import { InfoPageLayout } from "../../components/InfoPageLayout.jsx";

const CONTACT_EMAIL = "saran.k94444@gmail.com";

export function Contact() {
  const { t } = useTranslation();
  const [topic, setTopic] = useState("price");
  const [message, setMessage] = useState("");

  const topicLabels = {
    price: t("infoPages.contact.catPrice"),
    market: t("infoPages.contact.catMarket"),
    tamil: t("infoPages.contact.catTamil"),
    other: t("infoPages.contact.catOther"),
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    const subject = encodeURIComponent(
      `[Nalvilai] ${topicLabels[topic] || topicLabels.other}`
    );
    const body = encodeURIComponent(message.trim());
    window.location.href = `mailto:${CONTACT_EMAIL}?subject=${subject}&body=${body}`;
  };

  return (
    <InfoPageLayout
      title={t("infoPages.contact.title")}
      subtitle={t("infoPages.contact.subtitle")}
    >
      <section className="card info-card">
        <h2 className="section-title">
          {t("infoPages.contact.directTitle")}
        </h2>
        <p className="info-body">{t("infoPages.contact.directBody")}</p>

        <form className="info-contact-form" onSubmit={handleSubmit}>
          <div className="info-field">
            <label htmlFor="contact-email" className="info-field-label">
              {t("infoPages.contact.emailLabel")}
            </label>
            <a
              id="contact-email"
              href={`mailto:${CONTACT_EMAIL}`}
              className="info-email-link"
            >
              <Mail size={15} aria-hidden="true" />
              {CONTACT_EMAIL}
            </a>
          </div>

          <div className="info-field">
            <label htmlFor="contact-topic" className="info-field-label">
              {t("infoPages.contact.categoryLabel")}
            </label>
            <select
              id="contact-topic"
              className="info-select"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
            >
              <option value="price">{topicLabels.price}</option>
              <option value="market">{topicLabels.market}</option>
              <option value="tamil">{topicLabels.tamil}</option>
              <option value="other">{topicLabels.other}</option>
            </select>
          </div>

          <div className="info-field">
            <label htmlFor="contact-message" className="info-field-label">
              {t("infoPages.contact.messageLabel")}
            </label>
            <textarea
              id="contact-message"
              className="info-textarea"
              rows={4}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder={t("infoPages.contact.messagePlaceholder")}
              required
            />
          </div>

          <div className="info-action-row">
            <button type="submit" className="btn btn-primary">
              <Mail size={15} aria-hidden="true" />
              {t("infoPages.contact.sendBtn")}
            </button>
          </div>

          <p className="info-note">{t("infoPages.contact.noteText")}</p>
        </form>
      </section>
    </InfoPageLayout>
  );
}
