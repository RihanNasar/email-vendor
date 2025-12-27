import React, { useRef, useEffect } from "react";
import { Mail, Tag, ChevronDown, CheckCircle2 } from "lucide-react";
import type { CustomCategory } from "../types/email.types";

interface FilterBarProps {
  filter: string;
  setFilter: (filter: string) => void;
  customCategories: CustomCategory[];
  isCategoryDropdownOpen: boolean;
  setIsCategoryDropdownOpen: (open: boolean) => void;
}

export const FilterBar: React.FC<FilterBarProps> = ({
  filter,
  setFilter,
  customCategories,
  isCategoryDropdownOpen,
  setIsCategoryDropdownOpen,
}) => {
  const categoryDropdownRef = useRef<HTMLDivElement>(null);

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        categoryDropdownRef.current &&
        !categoryDropdownRef.current.contains(event.target as Node)
      ) {
        setIsCategoryDropdownOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [setIsCategoryDropdownOpen]);

  return (
    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 sm:gap-4">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-slate-900 flex items-center gap-2">
          <div className="p-2 bg-slate-900 text-white rounded-lg">
            <Mail size={24} />
          </div>
          Inbox
        </h1>
        <p className="text-slate-500 text-sm mt-1">
          Manage incoming shipping requests and logistics inquiries
        </p>
      </div>

      <div className="flex items-center gap-1 bg-white p-1 rounded-lg border border-slate-200 shadow-sm">
        {["all", "shipping", "query", "spam"].map((f) => (
          <button
            key={f}
            onClick={() => {
              setFilter(f);
              setIsCategoryDropdownOpen(false);
            }}
            className={`px-4 py-2 rounded-md text-sm font-medium transition-all capitalize whitespace-nowrap ${
              filter === f
                ? "bg-slate-900 text-white shadow-md"
                : "text-slate-500 hover:text-slate-900 hover:bg-slate-50"
            }`}
          >
            {f === "query" ? "Queries" : f}
          </button>
        ))}

        <div className="w-px h-5 bg-slate-200 mx-1"></div>

        <div className="relative" ref={categoryDropdownRef}>
          <button
            onClick={() => setIsCategoryDropdownOpen(!isCategoryDropdownOpen)}
            className={`px-4 py-2 rounded-md text-sm font-medium transition-all whitespace-nowrap flex items-center gap-2 ${
              !["all", "shipping", "query", "spam"].includes(filter)
                ? "bg-slate-900 text-white shadow-md"
                : "text-slate-500 hover:text-slate-900 hover:bg-slate-50"
            }`}
          >
            <Tag size={14} />
            <span>
              {!["all", "shipping", "query", "spam"].includes(filter)
                ? customCategories.find(
                    (c) => c.name.toLowerCase().replace(/\s+/g, "_") === filter
                  )?.name || "Categories"
                : "Categories"}
            </span>
            <ChevronDown
              size={14}
              className={`transition-transform ${
                isCategoryDropdownOpen ? "rotate-180" : ""
              }`}
            />
          </button>

          {isCategoryDropdownOpen && (
            <div className="absolute top-full right-0 mt-2 w-64 bg-white rounded-xl shadow-xl border border-slate-100 z-50 p-2 animate-in fade-in zoom-in-95 duration-100">
              <div className="text-xs font-bold text-slate-400 px-3 py-2 uppercase tracking-wider">
                Custom Categories
              </div>
              <div className="max-h-64 overflow-y-auto space-y-1">
                {customCategories.length === 0 ? (
                  <div className="px-3 py-4 text-center text-sm text-slate-400 italic">
                    No custom categories found
                  </div>
                ) : (
                  customCategories.map((cat) => {
                    const filterValue = cat.name
                      .toLowerCase()
                      .replace(/\s+/g, "_");
                    const isActive = filter === filterValue;
                    return (
                      <button
                        key={cat.id}
                        onClick={() => {
                          setFilter(filterValue);
                          setIsCategoryDropdownOpen(false);
                        }}
                        className={`w-full text-left px-3 py-2 rounded-lg text-sm font-medium transition-all flex items-center gap-3 ${
                          isActive
                            ? "bg-slate-50 text-slate-900"
                            : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                        }`}
                      >
                        <div
                          className={`w-2.5 h-2.5 rounded-full ring-2 ring-offset-1 ${
                            isActive ? "ring-slate-200" : "ring-transparent"
                          }`}
                          style={{ backgroundColor: cat.color }}
                        />
                        <span className="flex-1 truncate">{cat.name}</span>
                        {isActive && (
                          <CheckCircle2 size={14} className="text-slate-900" />
                        )}
                      </button>
                    );
                  })
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
