;; p1=r, p2=q, p3=p

(define (domain learned_domain)

 (:predicates
 	(r)
 	(q)
 	(p)
 )

 (:action a(0)
 	:parameters ()
 	:precondition (and
 		(r)
 		(q)
 		(p))
 	:effect (and
 		(q)
 		(not (r))
 		(not (p)))
 )

 (:action b(0)
 	:parameters ()
 	:precondition (and
 		(r))
 	:effect (and
 		(p)
 		(not (r))
 		(not (q)))
 )

 (:action c(0)
 	:parameters ()
 	:precondition (and)
 	:effect (and
 		(r)
 		(q))
 )

)