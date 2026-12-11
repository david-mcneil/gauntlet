(ns gauntlet.review-test
  "Review items: a branch someone has written goes through the gauntlet before
  its pull request. The reviewers check it first, the worker fixes what they
  reject on gauntlet/<id>, and nothing is merged."
  (:require [clojure.java.io :as io]
            [clojure.string :as str]
            [clojure.test :refer [deftest is testing]]
            [gauntlet.db :as db]
            [gauntlet.git :as git]
            [gauntlet.pipeline :as pipeline]
            [gauntlet.runtime.fake :as fake]
            [gauntlet.test-support :as ts]
            [gauntlet.views :as views]
            [next.jdbc :as jdbc]))

(defn- commit-on-branch!
  "Commits a change to branch in repo (creating the branch from main if it
  does not exist) and returns the new commit. Leaves main checked out."
  [repo branch filename text]
  (if (git/rev-parse repo (str "refs/heads/" branch))
    (git/git! repo "checkout" "--quiet" branch)
    (git/git! repo "checkout" "--quiet" "-b" branch))
  (ts/write-file! repo filename text)
  (let [sha (ts/commit-all! repo (str "edit " filename))]
    (git/git! repo "checkout" "--quiet" "main")
    sha))

(defn- add-review! [{:keys [ds]} branch]
  (db/add-item! ds {:title "My change" :spec "What the change should do." :kind "review" :branch branch}))

(defn- reject [request]
  (fake/write-json! (get-in request [:dirs :out]) "verdict.json"
                    {:verdict "reject" :summary "Needs work."
                     :findings [{:severity "blocking" :rule "A1" :message "Fix this."}]})
  {:exit 0})

(deftest approved-review-test
  (let [ctx    (ts/test-context {})
        repo   (get-in ctx [:config :repo])
        main   (git/rev-parse repo "main")
        head   (commit-on-branch! repo "feature" "feature.txt" "new\n")
        id     (add-review! ctx "feature")
        result (pipeline/run-next ctx)
        item   (db/item (:ds ctx) id)]
    (testing "every reviewer runs; with no rejection the worker is not needed"
      (is (= [:alpha :beta] (ts/agent-calls ctx))))
    (testing "the item is approved at the branch tip and nothing is merged"
      (is (= "approved" (:status result) (:status item)))
      (is (= head (:sha result) (:head-sha item)))
      (is (= main (:base-sha item) (git/rev-parse repo "main")))
      (is (nil? (:merged-sha item)))
      (is (= head (git/rev-parse repo (str "gauntlet/" id)))))
    (testing "reviewers judge the branch's commit against the description"
      (is (every? #(= head (:commit-sha %)) (db/verdicts (:ds ctx) id)))
      (let [req (first (filter :agent @(:calls ctx)))]
        (is (= "# My change\n\nWhat the change should do.\n"
               (slurp (io/file (get-in req [:dirs :task]) "task.md"))))
        (is (= (str main "\n") (slurp (io/file (get-in req [:dirs :task]) "base"))))))
    (testing "status history"
      (is (= ["queued" "reviewing" "approved"] (map :to-status (db/events (:ds ctx) id)))))))

(deftest rejection-goes-to-the-worker-test
  (let [n      (atom 0)
        worker (atom [])
        ctx    (ts/test-context {:alpha  (fn [r] (if (= 1 (swap! n inc)) (reject r) (fake/approve r)))
                                 :worker (fn [r] (swap! worker conj r) (fake/worker-done r))})
        repo   (get-in ctx [:config :repo])
        main   (git/rev-parse repo "main")
        tip    (commit-on-branch! repo "feature" "feature.txt" "draft\n")
        id     (add-review! ctx "feature")
        result (pipeline/run-next ctx)
        item   (db/item (:ds ctx) id)]
    (testing "the reviewers run first; a rejection sends the branch to the worker, then the reviewers again"
      (is (= [:alpha :worker :alpha :beta] (ts/agent-calls ctx))))
    (testing "the worker starts from the developer's tip and gets the blocking findings"
      (let [req (first @worker)]
        (is (= tip (git/rev-parse (get-in req [:dirs :work]) "HEAD~1")))
        (is (.exists (io/file (get-in req [:dirs :task]) "feedback.json")))))
    (testing "the approved commit builds on the branch, on gauntlet/<id>"
      (is (= "approved" (:status result) (:status item)))
      (is (= (str "gauntlet/" id) (:branch result)))
      (is (= (:head-sha item) (git/rev-parse repo (str "gauntlet/" id))))
      (is (git/ancestor? repo tip (:head-sha item)))
      (is (not= tip (:head-sha item))))
    (testing "the developer's branch and main are not changed"
      (is (= tip (git/rev-parse repo "feature")))
      (is (= main (git/rev-parse repo "main"))))
    (testing "status history"
      (is (= ["queued" "reviewing" "implementing" "reviewing" "approved"]
             (map :to-status (db/events (:ds ctx) id)))))))

(deftest review-round-limit-test
  (let [ctx  (ts/test-context {:alpha reject} {:max-rounds 2})
        repo (get-in ctx [:config :repo])
        _    (commit-on-branch! repo "feature" "feature.txt" "draft\n")
        id   (add-review! ctx "feature")
        result (pipeline/run-next ctx)]
    (is (= "needs_human" (:status result)))
    (is (= "rejected by alpha after 2 rounds" (:note (db/item (:ds ctx) id))))
    (is (= [:alpha :worker :alpha] (ts/agent-calls ctx)))))

(deftest review-of-branch-from-an-older-main-test
  (let [ctx  (ts/test-context {})
        repo (get-in ctx [:config :repo])
        old  (git/rev-parse repo "main")
        head (commit-on-branch! repo "feature" "feature.txt" "new\n")
        _    (ts/write-file! repo "other.txt" "moved on\n")
        _    (ts/commit-all! repo "main moves")
        id   (add-review! ctx "feature")]
    (pipeline/run-next ctx)
    (testing "the review covers only the branch's own commits"
      (is (= old (:base-sha (db/item (:ds ctx) id))))
      (is (= head (:head-sha (db/item (:ds ctx) id))))
      (is (= "approved" (:status (db/item (:ds ctx) id)))))))

(deftest review-needs-a-branch-with-new-commits-test
  (let [ctx  (ts/test-context {})
        repo (get-in ctx [:config :repo])]
    (testing "a missing branch"
      (add-review! ctx "no-such-branch")
      (is (= "branch not found in the project repo: no-such-branch" (:note (pipeline/run-next ctx)))))
    (testing "a branch with nothing beyond main"
      (git/git! repo "branch" "empty")
      (add-review! ctx "empty")
      (is (= "empty has no commits that are not on main" (:note (pipeline/run-next ctx)))))
    (is (empty? (ts/agent-calls ctx)))))

(deftest review-trace-test
  (let [n   (atom 0)
        ctx (ts/test-context {:alpha (fn [r] (if (= 1 (swap! n inc)) (reject r) (fake/approve r)))})
        repo (get-in ctx [:config :repo])
        _   (commit-on-branch! repo "feature" "feature.txt" "draft\n")
        id  (add-review! ctx "feature")
        _   (pipeline/run-next ctx)
        out (views/trace-lines (db/item (:ds ctx) id) (db/runs (:ds ctx) id)
                               (map #(assoc % :findings (db/findings (:ds ctx) (:id %))) (db/verdicts (:ds ctx) id))
                               (db/events (:ds ctx) id) false)
        txt (str/join "\n" out)]
    (is (str/includes? (first out) "review of feature"))
    (is (some #(= "   1  alpha ✗  ↺" %) out))
    (is (some #(= "   2  worker → alpha ✓ → beta ✓ ⇒ approved" %) out))
    (is (str/includes? txt (str "now at gauntlet/" id "; nothing was merged")))))

(deftest requeue-target-test
  (is (nil? (views/requeue-target {:kind "review" :status "approved"} [])))
  (is (= "reviewing" (views/requeue-target {:status "needs_human"}
                                           [{:from-status "reviewing" :to-status "needs_human"}]))))

(deftest kind-column-migration-test
  (let [path (str (ts/temp-dir) "/old.db")
        ds   (jdbc/get-datasource {:jdbcUrl (str "jdbc:sqlite:" path)})]
    (jdbc/execute! ds ["CREATE TABLE work_items (id INTEGER PRIMARY KEY, title TEXT NOT NULL, spec TEXT NOT NULL,
                        status TEXT NOT NULL, branch TEXT, base_sha TEXT, head_sha TEXT, merged_sha TEXT,
                        round INTEGER NOT NULL DEFAULT 0, note TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"])
    (jdbc/execute! ds ["INSERT INTO work_items (title, spec, status, created_at, updated_at)
                        VALUES ('old', 's', 'merged', 'x', 'x')"])
    (let [ds (db/open path)]
      (is (= "build" (:kind (db/item ds 1)))))))
