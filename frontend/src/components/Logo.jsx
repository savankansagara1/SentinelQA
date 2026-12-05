import React from "react";

export default function Logo() {
  return (
    <span className="logo-lockup">
      <svg
        width="32"
        height="32"
        viewBox="0 0 32 32"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="logo-svg"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id="sqGrad" x1="2" y1="2" x2="30" y2="30" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#6366F1" />
            <stop offset="55%" stopColor="#3B82F6" />
            <stop offset="100%" stopColor="#06B6D4" />
          </linearGradient>
        </defs>
        <rect x="1.5" y="1.5" width="29" height="29" rx="9" fill="url(#sqGrad)" />
        <rect x="1.5" y="1.5" width="29" height="29" rx="9" stroke="rgba(255,255,255,0.28)" strokeWidth="1" />
        {/* Optical scan lens / aperture */}
        <path
          d="M8.5 16C10.5 12.2 13.1 10.5 16 10.5C18.9 10.5 21.5 12.2 23.5 16C21.5 19.8 18.9 21.5 16 21.5C13.1 21.5 10.5 19.8 8.5 16Z"
          stroke="#FFFFFF"
          strokeWidth="1.9"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        {/* Verified QA pulse dot */}
        <circle cx="16" cy="16" r="2.75" fill="#FFFFFF" />
      </svg>
      <span className="logo-text">
        <span className="logo-name">Sentinel<span className="logo-accent">QA</span></span>
        <span className="logo-sub">Visual AI</span>
      </span>
    </span>
  );
}
