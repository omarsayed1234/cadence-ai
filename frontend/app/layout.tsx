import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "Cadence — Interview intelligence",
  description:
    "Private, multimodal interview practice and evidence-based coaching.",
};
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
