import React from "react";
import { X } from "lucide-react";

export default function Lightbox({ src, onClose }) {
  if (!src) return null;
  return (
    <div
      className="lightbox"
      role="dialog"
      aria-modal="true"
      aria-label="Screenshot preview"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <button
        type="button"
        className="lightbox-close"
        aria-label="Close preview"
        onClick={onClose}
      >
        <X size={20} />
      </button>
      <img src={src} alt="Evidence screenshot preview" />
    </div>
  );
}
