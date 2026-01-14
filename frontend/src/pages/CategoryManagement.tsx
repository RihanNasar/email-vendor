import React, { useState, useEffect } from "react";
import {
  Plus,
  Edit2,
  Trash2,
  Check,
  X,
  AlertCircle,
  Tag,
  Search,
} from "lucide-react";
import api from "../services/api";

interface CustomCategory {
  id: number;
  name: string;
  description: string;
  keywords: string[];
  color: string;
  active: boolean;
  created_at: string;
  updated_at: string;
}

interface CategoryFormData {
  name: string;
  description: string;
  keywords: string[];
  color: string;
}

interface CategoryCount {
  count: number;
  max_categories: number;
  remaining: number;
}

export const CategoryManagement: React.FC = () => {
  const [categories, setCategories] = useState<CustomCategory[]>([]);
  const [categoryCount, setCategoryCount] = useState<CategoryCount>({
    count: 0,
    max_categories: 5,
    remaining: 5,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [formData, setFormData] = useState<CategoryFormData>({
    name: "",
    description: "",
    keywords: [],
    color: "#6366f1",
  });
  const [keywordInput, setKeywordInput] = useState("");
  const [similarityWarning, setSimilarityWarning] = useState<string | null>(
    null
  );
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    fetchCategories();
    fetchCategoryCount();
  }, []);

  const fetchCategories = async () => {
    try {
      setLoading(true);
      const response = await api.get("/categories?active_only=false");
      setCategories(response.data);
      setError(null);
    } catch (err: any) {
      setError("Failed to load categories");
      console.error("Error fetching categories:", err);
    } finally {
      setLoading(false);
    }
  };

  const fetchCategoryCount = async () => {
    try {
      const response = await api.get("/categories/count");
      setCategoryCount(response.data);
    } catch (err) {
      console.error("Error fetching category count:", err);
    }
  };

  const checkSimilarity = async (name: string, excludeId?: number) => {
    if (!name.trim()) {
      setSimilarityWarning(null);
      return;
    }

    try {
      const response = await api.post("/categories/check-similarity", {
        name: name.trim(),
        exclude_id: excludeId,
      });

      if (response.data.is_similar) {
        setSimilarityWarning(response.data.message);
      } else {
        setSimilarityWarning(null);
      }
    } catch (err) {
      console.error("Error checking similarity:", err);
    }
  };

  const handleNameChange = (name: string) => {
    setFormData({ ...formData, name });
    // Debounce similarity check
    const timeoutId = setTimeout(() => {
      checkSimilarity(name, editingId || undefined);
    }, 500);
    return () => clearTimeout(timeoutId);
  };

  const addKeyword = () => {
    if (
      keywordInput.trim() &&
      !formData.keywords.includes(keywordInput.trim())
    ) {
      setFormData({
        ...formData,
        keywords: [...formData.keywords, keywordInput.trim()],
      });
      setKeywordInput("");
    }
  };

  const removeKeyword = (keyword: string) => {
    setFormData({
      ...formData,
      keywords: formData.keywords.filter((k) => k !== keyword),
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (
      similarityWarning &&
      !window.confirm(`${similarityWarning}\n\nDo you want to proceed anyway?`)
    ) {
      return;
    }

    setSubmitting(true);
    setError(null);

    try {
      if (editingId) {
        await api.put(`/categories/${editingId}`, formData);
      } else {
        await api.post("/categories", formData);
      }

      await fetchCategories();
      await fetchCategoryCount();
      resetForm();
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to save category");
    } finally {
      setSubmitting(false);
    }
  };

  const handleEdit = (category: CustomCategory) => {
    setEditingId(category.id);
    setFormData({
      name: category.name,
      description: category.description,
      keywords: category.keywords,
      color: category.color,
    });
    setShowForm(true);
    setSimilarityWarning(null);
  };

  const handleDelete = async (id: number) => {
    if (!window.confirm("Are you sure you want to delete this category?")) {
      return;
    }

    try {
      await api.delete(`/categories/${id}`);
      await fetchCategories();
      await fetchCategoryCount();
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to delete category");
    }
  };

  const resetForm = () => {
    setFormData({
      name: "",
      description: "",
      keywords: [],
      color: "#6366f1",
    });
    setKeywordInput("");
    setEditingId(null);
    setShowForm(false);
    setSimilarityWarning(null);
  };

  const activeCategories = categories.filter((c) => c.active);
  const canAddMore = categoryCount.remaining > 0;

  return (
    <div className="p-8 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between mb-8 gap-4">
        <div>
          <h1 className="text-3xl font-bold text-gray-900 tracking-tight">
            Custom Categories
          </h1>
          <p className="text-gray-500 mt-2">
            Manage your custom email categories for AI classification
          </p>
        </div>
        <div className="flex items-center gap-3 bg-white px-4 py-2 rounded-full border border-gray-100 shadow-sm">
          <div
            className={`w-2 h-2 rounded-full ${
              categoryCount.remaining === 0 ? "bg-red-500" : "bg-green-500"
            }`}
          />
          <span className="text-sm font-medium text-gray-600">
            {categoryCount.count} / {categoryCount.max_categories} used
          </span>
        </div>
      </div>

      {/* Error Alert */}
      {error && (
        <div className="bg-red-50 border border-red-100 text-red-600 px-4 py-3 rounded-xl flex items-center gap-3 mb-6">
          <AlertCircle size={18} />
          {error}
        </div>
      )}

      {/* Add Button */}
      {!showForm && canAddMore && (
        <button
          className="group flex items-center gap-2 bg-blue-600 hover:bg-blue-700 text-white px-6 py-3 rounded-xl font-medium transition-all duration-200 shadow-lg shadow-blue-600/20 hover:shadow-blue-600/30 hover:-translate-y-0.5 mb-8"
          onClick={() => setShowForm(true)}
        >
          <Plus size={20} />
          Add Custom Category
        </button>
      )}

      {/* Limit Reached Alert */}
      {!showForm && !canAddMore && (
        <div className="bg-amber-50 border border-amber-100 text-amber-700 px-4 py-3 rounded-xl flex items-center gap-3 mb-8">
          <AlertCircle size={18} />
          <span>
            You've reached the maximum of {categoryCount.max_categories} custom
            categories. Delete an existing category to add a new one.
          </span>
        </div>
      )}

      {/* Form */}
      {showForm && (
        <div className="bg-white p-8 rounded-3xl border border-gray-100 shadow-xl shadow-gray-200/50 mb-8 animate-in fade-in slide-in-from-bottom-4 duration-300">
          <div className="flex items-center justify-between mb-6">
            <h3 className="text-xl font-bold text-gray-900">
              {editingId ? "Edit Category" : "New Category"}
            </h3>
            <button
              onClick={resetForm}
              className="text-gray-400 hover:text-gray-600 transition-colors"
            >
              <X size={20} />
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-6">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="space-y-2">
                <label className="text-sm font-semibold text-gray-700">
                  Category Name
                </label>
                <input
                  type="text"
                  className="w-full px-4 py-3 rounded-xl border border-gray-200 focus:border-blue-500 focus:ring-2 focus:ring-blue-200 outline-none transition-all bg-gray-50 focus:bg-white"
                  value={formData.name}
                  onChange={(e) => handleNameChange(e.target.value)}
                  placeholder="e.g., Insurance Claims"
                  required
                  minLength={2}
                  maxLength={100}
                />
                {similarityWarning && (
                  <div className="flex items-start gap-2 text-amber-600 text-sm bg-amber-50 p-3 rounded-lg mt-2">
                    <AlertCircle size={16} className="shrink-0 mt-0.5" />
                    {similarityWarning}
                  </div>
                )}
              </div>

              <div className="space-y-2">
                <label className="text-sm font-semibold text-gray-700">
                  Color Tag
                </label>
                <div className="flex items-center gap-3">
                  <input
                    type="color"
                    className="h-12 w-20 rounded-lg cursor-pointer border border-gray-200 p-1 bg-white"
                    value={formData.color}
                    onChange={(e) =>
                      setFormData({ ...formData, color: e.target.value })
                    }
                  />
                  <span className="text-sm text-gray-500 font-mono">
                    {formData.color}
                  </span>
                </div>
              </div>
            </div>

            <div className="space-y-2">
              <label className="text-sm font-semibold text-gray-700">
                Description
              </label>
              <textarea
                className="w-full px-4 py-3 rounded-xl border border-gray-200 focus:border-blue-500 focus:ring-2 focus:ring-blue-200 outline-none transition-all bg-gray-50 focus:bg-white resize-none"
                value={formData.description}
                onChange={(e) =>
                  setFormData({ ...formData, description: e.target.value })
                }
                placeholder="Describe what types of emails belong in this category... (minimum 10 characters)"
                rows={3}
                required
                minLength={10}
              />
            </div>

            <div className="space-y-2">
              <label className="text-sm font-semibold text-gray-700">
                Keywords
              </label>
              <div className="flex gap-2 mb-3">
                <div className="relative flex-1">
                  <Search
                    className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"
                    size={18}
                  />
                  <input
                    type="text"
                    className="w-full pl-10 pr-4 py-3 rounded-xl border border-gray-200 focus:border-blue-500 focus:ring-2 focus:ring-blue-200 outline-none transition-all bg-gray-50 focus:bg-white"
                    value={keywordInput}
                    onChange={(e) => setKeywordInput(e.target.value)}
                    onKeyPress={(e) =>
                      e.key === "Enter" && (e.preventDefault(), addKeyword())
                    }
                    placeholder="Type a keyword and press Enter..."
                  />
                </div>
                <button
                  type="button"
                  onClick={addKeyword}
                  className="px-6 py-3 bg-gray-900 text-white rounded-xl font-medium hover:bg-gray-800 transition-colors"
                >
                  Add
                </button>
              </div>

              <div className="flex flex-wrap gap-2 min-h-[40px] p-4 bg-gray-50 rounded-xl border border-gray-100 border-dashed">
                {formData.keywords.length === 0 && (
                  <span className="text-gray-400 text-sm italic">
                    No keywords added yet
                  </span>
                )}
                {formData.keywords.map((keyword) => (
                  <span
                    key={keyword}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-white border border-gray-200 rounded-lg text-sm font-medium text-gray-700 shadow-sm group"
                  >
                    {keyword}
                    <button
                      type="button"
                      onClick={() => removeKeyword(keyword)}
                      className="text-gray-400 hover:text-red-500 transition-colors"
                    >
                      <X size={14} />
                    </button>
                  </span>
                ))}
              </div>
            </div>

            <div className="flex items-center gap-3 pt-4 border-t border-gray-100">
              <button
                type="submit"
                className="flex items-center gap-2 bg-blue-600 hover:bg-blue-700 text-white px-6 py-3 rounded-xl font-medium transition-all shadow-lg shadow-blue-600/20 hover:shadow-blue-600/30"
                disabled={submitting}
              >
                {submitting ? (
                  <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                ) : (
                  <Check size={18} />
                )}
                {editingId ? "Update Category" : "Create Category"}
              </button>
              <button
                type="button"
                className="px-6 py-3 text-gray-600 hover:bg-gray-100 rounded-xl font-medium transition-colors"
                onClick={resetForm}
              >
                Cancel
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {loading ? (
          <div className="col-span-full flex justify-center py-12">
            <div className="w-8 h-8 border-4 border-blue-100 border-t-blue-600 rounded-full animate-spin" />
          </div>
        ) : activeCategories.length === 0 ? (
          <div className="col-span-full bg-white p-12 rounded-3xl border border-gray-100 text-center">
            <div className="w-16 h-16 bg-blue-50 text-blue-600 rounded-2xl flex items-center justify-center mx-auto mb-4">
              <Tag size={32} />
            </div>
            <h3 className="text-xl font-bold text-gray-900 mb-2">
              No Custom Categories
            </h3>
            <p className="text-gray-500 max-w-md mx-auto">
              Create your first custom category to help the AI better classify
              your incoming emails.
            </p>
          </div>
        ) : (
          activeCategories.map((category) => (
            <div
              key={category.id}
              className="group bg-white p-6 rounded-3xl border border-gray-100 shadow-[0_2px_10px_rgba(0,0,0,0.02)] hover:shadow-[0_8px_30px_rgba(0,0,0,0.04)] hover:border-blue-100 transition-all duration-300"
            >
              <div className="flex justify-between items-start mb-4">
                <div className="flex items-center gap-3">
                  <div
                    className="w-10 h-10 rounded-2xl flex items-center justify-center shadow-sm"
                    style={{
                      backgroundColor: `${category.color}15`,
                      color: category.color,
                    }}
                  >
                    <Tag size={20} />
                  </div>
                  <h3 className="font-bold text-gray-900 text-lg">
                    {category.name}
                  </h3>
                </div>
                <div className="flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                  <button
                    className="p-2 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors"
                    onClick={() => handleEdit(category)}
                    title="Edit"
                  >
                    <Edit2 size={16} />
                  </button>
                  <button
                    className="p-2 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors"
                    onClick={() => handleDelete(category.id)}
                    title="Delete"
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              </div>

              <p className="text-gray-500 text-sm mb-6 line-clamp-2 h-10">
                {category.description}
              </p>

              <div className="space-y-3">
                <div className="flex items-center gap-2 text-xs font-semibold text-gray-400 uppercase tracking-wider">
                  <Search size={12} />
                  <span>Keywords</span>
                </div>
                <div className="flex flex-wrap gap-2">
                  {category.keywords.length > 0 ? (
                    category.keywords.slice(0, 3).map((keyword) => (
                      <span
                        key={keyword}
                        className="px-2.5 py-1 bg-gray-50 text-gray-600 text-xs font-medium rounded-md border border-gray-100"
                      >
                        {keyword}
                      </span>
                    ))
                  ) : (
                    <span className="text-gray-400 text-xs italic">
                      No keywords defined
                    </span>
                  )}
                  {category.keywords.length > 3 && (
                    <span className="px-2 py-1 text-gray-400 text-xs font-medium">
                      +{category.keywords.length - 3} more
                    </span>
                  )}
                </div>
              </div>

              <div className="mt-6 pt-4 border-t border-gray-50 flex justify-between items-center text-xs text-gray-400">
                <span>
                  Created {new Date(category.created_at).toLocaleDateString()}
                </span>
                <div
                  className="w-2 h-2 rounded-full bg-green-500"
                  title="Active"
                />
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};

export default CategoryManagement;
