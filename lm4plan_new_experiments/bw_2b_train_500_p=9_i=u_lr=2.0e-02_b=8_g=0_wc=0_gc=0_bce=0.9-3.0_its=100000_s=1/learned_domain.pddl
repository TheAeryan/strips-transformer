(define (domain learned_domain)

 (:predicates
 	(p1)
 	(p2)
 	(p3)
 	(p4)
 	(p5)
 	(p6)
 	(p7)
 	(p8)
 	(p9)
 )

 (:action pick-up(0)
 	:parameters ()
 	:precondition (and
 		(p1)
 		(p4)
 		(p5)
 		(p7))
 	:effect (and
 		(p2)
 		(p3)
 		(p5)
 		(p8)
 		(not (p4))
 		(not (p7)))
 )

 (:action pick-up(1)
 	:parameters ()
 	:precondition (and
 		(p4)
 		(p5)
 		(p7))
 	:effect (and
 		(p3)
 		(p6)
 		(not (p2))
 		(not (p4))
 		(not (p5))
 		(not (p7))
 		(not (p9)))
 )

 (:action put-down(0)
 	:parameters ()
 	:precondition (and
 		(p3)
 		(p8)
 		(p9))
 	:effect (and
 		(p3)
 		(p4)
 		(p5)
 		(p7)
 		(not (p2))
 		(not (p8)))
 )

 (:action put-down(1)
 	:parameters ()
 	:precondition (and
 		(p3)
 		(p6))
 	:effect (and
 		(p4)
 		(p5)
 		(p7)
 		(p9)
 		(not (p3))
 		(not (p6)))
 )

 (:action stack(0_1)
 	:parameters ()
 	:precondition (and
 		(p2)
 		(p9))
 	:effect (and
 		(p4)
 		(p8)
 		(p9)
 		(not (p2))
 		(not (p3))
 		(not (p5))
 		(not (p6)))
 )

 (:action stack(1_0)
 	:parameters ()
 	:precondition (and
 		(p3)
 		(p6))
 	:effect (and
 		(p2)
 		(p5)
 		(not (p3))
 		(not (p4))
 		(not (p7)))
 )

 (:action unstack(0_1)
 	:parameters ()
 	:precondition (and
 		(p4)
 		(p8)
 		(p9))
 	:effect (and
 		(p1)
 		(p2)
 		(p3)
 		(p7)
 		(p9)
 		(not (p4)))
 )

 (:action unstack(1_0)
 	:parameters ()
 	:precondition (and
 		(p2)
 		(p5)
 		(p6))
 	:effect (and
 		(p1)
 		(p3)
 		(not (p2))
 		(not (p4))
 		(not (p5))
 		(not (p7))
 		(not (p9)))
 )

)