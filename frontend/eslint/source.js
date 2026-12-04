const noDocComment = {
  meta: {
    type: "suggestion",
    docs: { description: "No /** */ doc comments: names and types carry the meaning." },
    schema: [],
    messages: {
      docComment:
        "Doc comments go. Rename, type or extract until the code needs none; a gotcha forced by something we can't change is one `//` line.",
    },
  },
  create(context) {
    return {
      Program() {
        for (const comment of context.sourceCode.getAllComments()) {
          if (comment.type === "Block" && comment.value.startsWith("*")) {
            context.report({ loc: comment.loc, messageId: "docComment" });
          }
        }
      },
    };
  },
};

const datesFromDomain = {
  meta: {
    type: "problem",
    docs: { description: "Parse dates through src/domain/date.ts, which reads a date-only string as a calendar day." },
    schema: [],
    messages: {
      parse:
        "Parse dates with src/domain/date.ts: `new Date(\"2026-05-01\")` is UTC midnight, the day before in the Americas.",
    },
  },
  create(context) {
    return {
      "NewExpression[callee.name='Date'][arguments.length>0]"(node) {
        context.report({ node, messageId: "parse" });
      },
      "CallExpression[callee.object.name='Date'][callee.property.name='parse']"(node) {
        context.report({ node, messageId: "parse" });
      },
    };
  },
};

export default {
  meta: { name: "source" },
  rules: {
    "no-doc-comment": noDocComment,
    "dates-from-domain": datesFromDomain,
  },
};
