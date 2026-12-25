import { useEffect } from "react";

/** Private pages stay out of search engines. Only the website itself may be found. */
export function useNoIndex() {
  useEffect(() => {
    const tag = document.createElement("meta");
    tag.name = "robots";
    tag.content = "noindex";
    document.head.append(tag);
    return () => tag.remove();
  }, []);
}
