import Nav from "@/components/Nav";

export default function PainelLayout({ children }: LayoutProps<"/">) {
  return (
    <>
      <Nav />
      <main className="moldura">{children}</main>
    </>
  );
}
