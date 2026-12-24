import "./globals.css";
import type { ReactNode } from "react";

export const metadata = { title: "Genie by Twiggy", description: "Order food by asking" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400;12..96,600;12..96,800&display=swap"
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
